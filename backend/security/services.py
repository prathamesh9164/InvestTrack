import hmac
import logging
import math
from dataclasses import dataclass
from datetime import timedelta
from typing import Literal

from django.db import DatabaseError, transaction as db_transaction
from django.utils import timezone

from .models import PasscodeAttemptState

logger = logging.getLogger(__name__)

MAX_FREE_ATTEMPTS = 4
COOLDOWN_SCHEDULE_SECONDS = (30, 60, 120, 300, 900)


@dataclass(frozen=True)
class PasscodeVerifyResult:
    outcome: Literal["AUTHENTICATED", "INVALID", "LOCKED", "DB_ERROR"]
    retry_after_seconds: int = 0


def compute_cooldown_seconds(failed_attempts: int) -> int:
    """
    Bounded progressive cooldown schedule (never permanent):
    1-4 failures: 0s
    5: 30s, 6: 60s, 7: 120s, 8: 300s, 9+: 900s (15 min cap).
    """
    if failed_attempts <= MAX_FREE_ATTEMPTS:
        return 0
    idx = min(failed_attempts - MAX_FREE_ATTEMPTS - 1, len(COOLDOWN_SCHEDULE_SECONDS) - 1)
    return COOLDOWN_SCHEDULE_SECONDS[idx]


def verify_passcode_with_lockout(
    submitted_passcode: str,
    configured_secret: str,
    *,
    scope_key: str = "global",
) -> PasscodeVerifyResult:
    """
    Atomically verify passcode against configured_secret with persistent DB-backed
    progressive lockout. Fails closed on database errors. Never stores or logs passcodes.
    """
    try:
        with db_transaction.atomic():
            state = (
                PasscodeAttemptState.objects.select_for_update()
                .filter(scope_key=scope_key)
                .first()
            )
            if state is None:
                logger.error(
                    "PasscodeAttemptState row missing for scope '%s'; failing closed.",
                    scope_key,
                )
                return PasscodeVerifyResult(outcome="DB_ERROR")

            # Capture timestamp only after acquiring the row lock
            now = timezone.now()

            if state.locked_until is not None and state.locked_until > now:
                retry_after = max(1, math.ceil((state.locked_until - now).total_seconds()))
                return PasscodeVerifyResult(outcome="LOCKED", retry_after_seconds=retry_after)

            is_valid = bool(submitted_passcode) and hmac.compare_digest(
                submitted_passcode, configured_secret
            )
            if is_valid:
                state.failed_attempts = 0
                state.last_failed_at = None
                state.locked_until = None
                state.save(update_fields=["failed_attempts", "last_failed_at", "locked_until", "updated_at"])
                return PasscodeVerifyResult(outcome="AUTHENTICATED")

            state.failed_attempts += 1
            state.last_failed_at = now
            cooldown = compute_cooldown_seconds(state.failed_attempts)
            if cooldown > 0:
                state.locked_until = now + timedelta(seconds=cooldown)
                state.save(
                    update_fields=["failed_attempts", "last_failed_at", "locked_until", "updated_at"]
                )
                return PasscodeVerifyResult(outcome="LOCKED", retry_after_seconds=cooldown)

            state.locked_until = None
            state.save(update_fields=["failed_attempts", "last_failed_at", "locked_until", "updated_at"])
            return PasscodeVerifyResult(outcome="INVALID")
    except DatabaseError as exc:
        logger.error("Passcode lockout persistence error: %s", exc.__class__.__name__)
        return PasscodeVerifyResult(outcome="DB_ERROR")
