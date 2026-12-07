import uuid
from django.db import models
from django.db.models import Q


class PasscodeAttemptState(models.Model):
    """
    Persistent brute-force protection state for single-user passcode login.
    Kept separate from portfolio/transaction models. Never stores passcodes.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    scope_key = models.CharField(max_length=128, unique=True, db_index=True)
    failed_attempts = models.PositiveIntegerField(default=0)
    last_failed_at = models.DateTimeField(null=True, blank=True)
    locked_until = models.DateTimeField(null=True, blank=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "security_passcode_attempts"
        constraints = [
            models.CheckConstraint(
                check=Q(failed_attempts__gte=0),
                name="chk_passcode_failed_attempts_non_negative",
            ),
        ]

    def __str__(self) -> str:
        return f"PasscodeAttemptState({self.scope_key}, failed={self.failed_attempts})"
