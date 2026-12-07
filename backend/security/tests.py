import threading
import time
import unittest
from datetime import timedelta
from unittest.mock import patch

from django.core.cache import cache
from django.db import DatabaseError, close_old_connections, connection, connections, transaction as db_transaction
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from .models import PasscodeAttemptState
from .services import compute_cooldown_seconds, verify_passcode_with_lockout


@override_settings(APP_ACCESS_SECRET="correct-passcode-123")
class PersistentPasscodeLockoutTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()

    def test_progressive_cooldown_schedule_is_bounded(self):
        self.assertEqual(compute_cooldown_seconds(1), 0)
        self.assertEqual(compute_cooldown_seconds(4), 0)
        self.assertEqual(compute_cooldown_seconds(5), 30)
        self.assertEqual(compute_cooldown_seconds(6), 60)
        self.assertEqual(compute_cooldown_seconds(7), 120)
        self.assertEqual(compute_cooldown_seconds(8), 300)
        self.assertEqual(compute_cooldown_seconds(9), 900)
        self.assertEqual(compute_cooldown_seconds(50), 900)

    def test_lockout_persists_across_cache_clear_and_recovers_after_cooldown(self):
        # 1. First 4 wrong attempts -> 403
        for _ in range(4):
            res = self.client.post("/api/auth/login/", {"passcode": "wrong"}, format="json")
            self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

        # 5th wrong attempt triggers 30s lockout (429 + Retry-After)
        res5 = self.client.post("/api/auth/login/", {"passcode": "wrong"}, format="json")
        self.assertEqual(res5.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertIn("Retry-After", res5.headers)
        self.assertEqual(res5.data["retry_after_seconds"], 30)

        # 2. Clearing in-memory cache does NOT clear lockout (persistent DB state)
        cache.clear()
        during_lock = self.client.post(
            "/api/auth/login/", {"passcode": "correct-passcode-123"}, format="json"
        )
        self.assertEqual(during_lock.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertEqual(
            self.client.get("/api/portfolio/summary/").status_code, status.HTTP_403_FORBIDDEN
        )

        # 3. Simulate cooldown expiration -> correct passcode succeeds & resets failed_attempts
        state = PasscodeAttemptState.objects.get(scope_key="global")
        self.assertEqual(state.failed_attempts, 5)
        state.locked_until = timezone.now() - timedelta(seconds=1)
        state.save(update_fields=["locked_until"])

        ok = self.client.post(
            "/api/auth/login/", {"passcode": "correct-passcode-123"}, format="json"
        )
        self.assertEqual(ok.status_code, status.HTTP_200_OK)
        self.assertTrue(ok.data["authenticated"])

        state.refresh_from_db()
        self.assertEqual(state.failed_attempts, 0)
        self.assertIsNone(state.locked_until)

        # Authenticated session works, logout revokes
        self.assertEqual(
            self.client.get("/api/portfolio/summary/").status_code, status.HTTP_200_OK
        )
        self.client.post("/api/auth/logout/")
        self.assertEqual(
            self.client.get("/api/portfolio/summary/").status_code, status.HTTP_403_FORBIDDEN
        )

    def test_database_error_fails_closed_never_allowing_unprotected_login(self):
        with patch(
            "security.services.PasscodeAttemptState.objects.select_for_update",
            side_effect=DatabaseError("DB connection lost"),
        ):
            res = self.client.post(
                "/api/auth/login/", {"passcode": "correct-passcode-123"}, format="json"
            )
            self.assertEqual(res.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
            self.assertEqual(
                self.client.get("/api/portfolio/summary/").status_code,
                status.HTTP_403_FORBIDDEN,
            )

    def test_atomic_state_increments_and_never_stores_passcode(self):
        verify_passcode_with_lockout("secret-attempt-xyz", "correct-passcode-123")
        verify_passcode_with_lockout("secret-attempt-abc", "correct-passcode-123")
        state = PasscodeAttemptState.objects.get(scope_key="global")
        self.assertEqual(state.failed_attempts, 2)
        self.assertIsNotNone(state.last_failed_at)
        self.assertNotIn("secret-attempt", str(state.__dict__))

    def test_global_state_seeded_by_migration_and_missing_row_fails_closed(self):
        # 1. Global row is pre-seeded by migration 0001_initial
        self.assertTrue(PasscodeAttemptState.objects.filter(scope_key="global").exists())

        # 2. If global row is unexpectedly missing, login fails closed (503) even with valid passcode
        PasscodeAttemptState.objects.filter(scope_key="global").delete()
        res = self.client.post(
            "/api/auth/login/", {"passcode": "correct-passcode-123"}, format="json"
        )
        self.assertEqual(res.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        self.assertEqual(
            self.client.get("/api/portfolio/summary/").status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_sequential_mixed_attempts_and_post_lock_timestamp_boundary(self):
        # Simulate mixed invalid and valid attempts before lockout
        r1 = verify_passcode_with_lockout("wrong-1", "correct-passcode-123")
        r2 = verify_passcode_with_lockout("wrong-2", "correct-passcode-123")
        self.assertEqual(r1.outcome, "INVALID")
        self.assertEqual(r2.outcome, "INVALID")

        r3 = verify_passcode_with_lockout("correct-passcode-123", "correct-passcode-123")
        self.assertEqual(r3.outcome, "AUTHENTICATED")
        self.assertEqual(PasscodeAttemptState.objects.get(scope_key="global").failed_attempts, 0)

        # Trigger lockout and verify timestamp captured after select_for_update() governs expiry
        state = PasscodeAttemptState.objects.get(scope_key="global")
        base_time = timezone.now()
        state.failed_attempts = 5
        state.locked_until = base_time + timedelta(seconds=10)
        state.save(update_fields=["failed_attempts", "locked_until"])

        # While waiting for lock, time advances past locked_until -> post-lock timezone.now() allows recovery
        with patch("security.services.timezone.now", return_value=base_time + timedelta(seconds=11)):
            recovered = verify_passcode_with_lockout("correct-passcode-123", "correct-passcode-123")
            self.assertEqual(recovered.outcome, "AUTHENTICATED")
            state.refresh_from_db()
            self.assertEqual(state.failed_attempts, 0)
            self.assertIsNone(state.locked_until)


@unittest.skipUnless(connection.vendor == "postgresql", "Requires PostgreSQL row-level locking")
@override_settings(APP_ACCESS_SECRET="correct-passcode-123")
class PostgresPasscodeConcurrencyTests(TransactionTestCase):
    """
    Multi-connection PostgreSQL concurrency tests using independent DB connections,
    separate threads, and deterministic synchronization barriers.
    """

    def setUp(self):
        PasscodeAttemptState.objects.update_or_create(
            scope_key="global",
            defaults={
                "failed_attempts": 0,
                "last_failed_at": None,
                "locked_until": None,
            },
        )

    def _run_concurrent_attempts(self, passcodes: list[str]):
        barrier = threading.Barrier(len(passcodes))
        results: list = [None] * len(passcodes)
        errors: list[BaseException] = []

        def worker(idx: int, code: str):
            close_old_connections()
            try:
                barrier.wait(timeout=15)
                results[idx] = verify_passcode_with_lockout(code, "correct-passcode-123")
            except BaseException as exc:  # pragma: no cover - captured for assertion
                errors.append(exc)
            finally:
                connections.close_all()

        threads = [
            threading.Thread(target=worker, args=(i, code))
            for i, code in enumerate(passcodes)
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=30)

        self.assertEqual(errors, [], f"Unexpected thread errors: {errors}")
        return results

    def test_two_simultaneous_invalid_attempts_no_lost_updates(self):
        results = self._run_concurrent_attempts(["wrong-1", "wrong-2"])
        self.assertEqual([r.outcome for r in results], ["INVALID", "INVALID"])
        state = PasscodeAttemptState.objects.get(scope_key="global")
        self.assertEqual(state.failed_attempts, 2)
        self.assertIsNone(state.locked_until)

    def test_five_simultaneous_invalid_attempts_trigger_cooldown_without_bypass(self):
        results = self._run_concurrent_attempts(["w1", "w2", "w3", "w4", "w5"])
        outcomes = [r.outcome for r in results]
        self.assertEqual(outcomes.count("INVALID"), 4)
        self.assertEqual(outcomes.count("LOCKED"), 1)
        state = PasscodeAttemptState.objects.get(scope_key="global")
        self.assertEqual(state.failed_attempts, 5)
        self.assertIsNotNone(state.locked_until)

    def test_simultaneous_valid_and_invalid_attempts_consistent_state(self):
        results = self._run_concurrent_attempts(["correct-passcode-123", "wrong-attempt"])
        outcomes = {r.outcome for r in results}
        self.assertEqual(outcomes, {"AUTHENTICATED", "INVALID"})
        state = PasscodeAttemptState.objects.get(scope_key="global")
        self.assertIn(state.failed_attempts, (0, 1))
        self.assertIsNone(state.locked_until)

    def test_wait_for_row_lock_near_cooldown_boundary_uses_post_lock_time(self):
        state = PasscodeAttemptState.objects.get(scope_key="global")
        state.failed_attempts = 5
        state.locked_until = timezone.now() + timedelta(milliseconds=600)
        state.save(update_fields=["failed_attempts", "locked_until"])

        lock_acquired = threading.Event()
        errors: list[BaseException] = []
        result_holder: list = []

        def lock_holder():
            close_old_connections()
            try:
                with db_transaction.atomic():
                    PasscodeAttemptState.objects.select_for_update().get(scope_key="global")
                    lock_acquired.set()
                    time.sleep(0.9)
            except BaseException as exc:  # pragma: no cover
                errors.append(exc)
            finally:
                connections.close_all()

        def waiter():
            close_old_connections()
            try:
                lock_acquired.wait(timeout=15)
                result_holder.append(
                    verify_passcode_with_lockout("correct-passcode-123", "correct-passcode-123")
                )
            except BaseException as exc:  # pragma: no cover
                errors.append(exc)
            finally:
                connections.close_all()

        t1 = threading.Thread(target=lock_holder)
        t2 = threading.Thread(target=waiter)
        t1.start()
        t2.start()
        t1.join(timeout=30)
        t2.join(timeout=30)

        self.assertEqual(errors, [], f"Unexpected thread errors: {errors}")
        self.assertEqual(len(result_holder), 1)
        self.assertEqual(result_holder[0].outcome, "AUTHENTICATED")
        state.refresh_from_db()
        self.assertEqual(state.failed_attempts, 0)
        self.assertIsNone(state.locked_until)

    def test_concurrent_requests_during_active_lockout_do_not_modify_counter(self):
        state = PasscodeAttemptState.objects.get(scope_key="global")
        state.failed_attempts = 5
        state.locked_until = timezone.now() + timedelta(seconds=60)
        state.save(update_fields=["failed_attempts", "locked_until"])

        results = self._run_concurrent_attempts(
            ["correct-passcode-123", "wrong-1", "wrong-2"]
        )
        self.assertTrue(all(r.outcome == "LOCKED" for r in results))
        state.refresh_from_db()
        self.assertEqual(state.failed_attempts, 5)
