from django.core.management.base import BaseCommand
from market_data.services.stock_price_service import sync_indian_stocks


class Command(BaseCommand):
    help = "Idempotently synchronize Indian stock/ETF prices via Upstox."

    def handle(self, *args, **options):
        log = sync_indian_stocks()
        self.stdout.write(
            f"Indian stocks sync finished: status={log.status}, "
            f"inserted={log.records_inserted}, updated={log.records_updated}, "
            f"failures={log.failures_count}"
        )
