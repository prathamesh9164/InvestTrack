from datetime import datetime
from django.core.management.base import BaseCommand, CommandError
from analytics.services.historical_snapshot_service import generate_daily_snapshot


class Command(BaseCommand):
    help = "Idempotently generate daily PortfolioSnapshot and HoldingSnapshot records."

    def add_arguments(self, parser):
        parser.add_argument(
            "--date",
            type=str,
            default=None,
            help="Optional snapshot date in YYYY-MM-DD format.",
        )

    def handle(self, *args, **options):
        target_date = None
        if options["date"]:
            try:
                target_date = datetime.strptime(options["date"], "%Y-%m-%d").date()
            except ValueError as exc:
                raise CommandError("Invalid --date; expected YYYY-MM-DD.") from exc

        snapshot, created = generate_daily_snapshot(snapshot_date=target_date)
        self.stdout.write(
            f"Daily snapshot ({snapshot.snapshot_date}): created={created}, "
            f"completeness={snapshot.valuation_completeness}"
        )
