from django.core.management.base import BaseCommand
from market_data.services.exchange_rate_service import sync_usd_inr_rate


class Command(BaseCommand):
    help = "Idempotently synchronize latest USD/INR reference rate via Frankfurter."

    def handle(self, *args, **options):
        log = sync_usd_inr_rate()
        self.stdout.write(
            f"USD/INR sync finished: status={log.status}, "
            f"inserted={log.records_inserted}, updated={log.records_updated}, "
            f"failures={log.failures_count}"
        )
