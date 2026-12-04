from django.core.management.base import BaseCommand
from sip.models import SIPPlan
from sip.services import generate_installments_for_plan


class Command(BaseCommand):
    help = "Idempotently generate upcoming monthly installments for all ACTIVE SIP plans."

    def add_arguments(self, parser):
        parser.add_argument(
            "--horizon",
            type=int,
            default=12,
            help="Number of future months to schedule (default: 12).",
        )

    def handle(self, *args, **options):
        horizon = options["horizon"]
        active_plans = SIPPlan.objects.filter(status=SIPPlan.Status.ACTIVE)
        total_created = 0
        for plan in active_plans:
            created = generate_installments_for_plan(plan, horizon_months=horizon)
            total_created += len(created)

        self.stdout.write(
            f"SIP schedule check complete: active_plans={active_plans.count()}, "
            f"installments_created={total_created}"
        )
