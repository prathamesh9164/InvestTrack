from django.core.management.base import BaseCommand
from market_data.services.stock_price_service import sync_us_stocks


class Command(BaseCommand):
    help = "Idempotently synchronize US stock/ETF EOD prices via Massive."

    def handle(self, *args, **options):
        log = sync_us_stocks()
        self.stdout.write(
            f"US stocks sync finished: status={log.status}, "
            f"inserted={log.records_inserted}, updated={log.records_updated}, "
            f"failures={log.failures_count}"
        )
