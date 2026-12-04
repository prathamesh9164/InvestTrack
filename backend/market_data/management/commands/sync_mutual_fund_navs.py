from django.core.management.base import BaseCommand
from market_data.services.nav_sync_service import sync_mutual_fund_navs


class Command(BaseCommand):
    help = "Idempotently synchronize Indian mutual fund NAVs via MFapi.in."

    def add_arguments(self, parser):
        parser.add_argument(
            "--full",
            action="store_true",
            help="Fetch recent historical NAVs instead of latest only.",
        )

    def handle(self, *args, **options):
        log = sync_mutual_fund_navs(incremental=not options["full"])
        self.stdout.write(
            f"MF NAV sync finished: status={log.status}, "
            f"inserted={log.records_inserted}, updated={log.records_updated}, "
            f"failures={log.failures_count}"
        )
