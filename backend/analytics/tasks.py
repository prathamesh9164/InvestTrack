import logging
from celery import shared_task

from .services.historical_snapshot_service import generate_daily_snapshot

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=1)
def generate_daily_portfolio_snapshot_task(self):
    """
    Idempotent daily snapshot task scheduled after India, MF NAV, and US market closes.
    """
    try:
        snapshot, created = generate_daily_snapshot()
        return {
            "snapshot_id": str(snapshot.id),
            "snapshot_date": snapshot.snapshot_date.isoformat(),
            "created": created,
            "completeness": snapshot.valuation_completeness,
        }
    except Exception as exc:
        logger.warning("Daily portfolio snapshot skipped or failed: %s", exc)
        return {"created": False, "error": str(exc)}
