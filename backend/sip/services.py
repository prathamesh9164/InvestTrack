import calendar
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from django.db import transaction as db_transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from mutual_funds.models import MutualFundScheme
from transactions.models import Transaction
from transactions.services import create_transaction
from .models import SIPInstallment, SIPPlan


def compute_monthly_due_date(year: int, month: int, installment_day: int) -> date:
    """
    Compute the due date for a given (year, month) clamping installment_day
    to the last calendar day of that month (handles 28/29/30/31 and leap years).
    """
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(installment_day, last_day))


def _add_months(base: date, months: int) -> date:
    total_months = (base.year * 12 + (base.month - 1)) + months
    year = total_months // 12
    month = (total_months % 12) + 1
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(base.day, last_day))


def _refresh_plan_next_date_and_completion(plan: SIPPlan) -> None:
    next_sched = (
        plan.installments.filter(status=SIPInstallment.Status.SCHEDULED)
        .order_by("due_date")
        .first()
    )
    plan.next_installment_date = next_sched.due_date if next_sched else None

    if plan.status == SIPPlan.Status.ACTIVE and plan.next_installment_date is None:
        if plan.total_planned_installments is not None:
            total_count = plan.installments.count()
            if total_count >= plan.total_planned_installments:
                plan.status = SIPPlan.Status.COMPLETED
        elif plan.end_date is not None and timezone.localdate() > plan.end_date:
            plan.status = SIPPlan.Status.COMPLETED

    plan.save(update_fields=["next_installment_date", "status", "updated_at"])


@db_transaction.atomic
def generate_installments_for_plan(
    plan: SIPPlan,
    *,
    horizon_months: int = 12,
    reference_date: date | None = None,
) -> list[SIPInstallment]:
    """
    Idempotently generate upcoming monthly SCHEDULED installments for an ACTIVE SIPPlan.
    Respects start_date, end_date, total_planned_installments, and never duplicates due_date.
    """
    if plan.status != SIPPlan.Status.ACTIVE:
        return []

    if plan.frequency != SIPPlan.Frequency.MONTHLY:
        raise ValidationError({"frequency": "Only MONTHLY SIP frequency is supported currently."})

    today = reference_date or timezone.localdate()
    anchor = max(plan.start_date, today)
    horizon_limit = _add_months(anchor, horizon_months)
    if plan.end_date and plan.end_date < horizon_limit:
        horizon_limit = plan.end_date

    existing_dates = set(plan.installments.values_list("due_date", flat=True))
    existing_count = len(existing_dates)
    created: list[SIPInstallment] = []

    year = plan.start_date.year
    month = plan.start_date.month

    while True:
        due = compute_monthly_due_date(year, month, plan.installment_day)
        if due > horizon_limit:
            break

        if due >= plan.start_date:
            if plan.total_planned_installments is not None and (
                existing_count + len(created) >= plan.total_planned_installments
            ):
                break

            if due not in existing_dates:
                inst = SIPInstallment.objects.create(
                    sip_plan=plan,
                    due_date=due,
                    expected_amount=plan.monthly_amount,
                    status=SIPInstallment.Status.SCHEDULED,
                )
                created.append(inst)
                existing_dates.add(due)

        if month == 12:
            year += 1
            month = 1
        else:
            month += 1

    _refresh_plan_next_date_and_completion(plan)
    return created


@db_transaction.atomic
def create_sip_plan(
    *,
    scheme: MutualFundScheme,
    name: str = "",
    monthly_amount: Decimal,
    start_date: date,
    installment_day: int,
    end_date: date | None = None,
    total_planned_installments: int | None = None,
    horizon_months: int = 12,
) -> SIPPlan:
    """Validate and create an ACTIVE SIPPlan with initial scheduled installments."""
    if monthly_amount <= Decimal("0"):
        raise ValidationError({"monthly_amount": "Monthly SIP amount must be greater than zero."})
    if installment_day < 1 or installment_day > 31:
        raise ValidationError({"installment_day": "Installment day must be between 1 and 31."})
    if end_date is not None and end_date < start_date:
        raise ValidationError({"end_date": "End date cannot be earlier than start date."})

    plan = SIPPlan.objects.create(
        asset=scheme.asset,
        name=name.strip(),
        monthly_amount=monthly_amount,
        currency=scheme.asset.currency,
        frequency=SIPPlan.Frequency.MONTHLY,
        start_date=start_date,
        end_date=end_date,
        installment_day=installment_day,
        total_planned_installments=total_planned_installments,
        status=SIPPlan.Status.ACTIVE,
    )
    generate_installments_for_plan(plan, horizon_months=horizon_months)
    plan.refresh_from_db()
    return plan


@db_transaction.atomic
def execute_installment(
    installment: SIPInstallment,
    *,
    execution_date: date,
    actual_amount: Decimal,
    nav: Decimal,
    units_allotted: Decimal | None = None,
    notes: str = "",
    external_reference: str = "",
) -> SIPInstallment:
    """
    Atomically execute a SCHEDULED SIP installment:
    1. Calculate units = actual_amount / nav (or validate manual units override).
    2. Create a BUY Transaction (source='SIP') in the ledger.
    3. Link transaction and mark installment EXECUTED.
    """
    locked = SIPInstallment.objects.select_for_update().select_related("sip_plan__asset").get(
        pk=installment.pk
    )
    if locked.status != SIPInstallment.Status.SCHEDULED:
        raise ValidationError(
            {"status": f"Cannot execute installment with status '{locked.status}'."}
        )
    if actual_amount <= Decimal("0"):
        raise ValidationError({"actual_amount": "Actual invested amount must be greater than zero."})
    if nav <= Decimal("0"):
        raise ValidationError({"nav": "NAV must be greater than zero."})

    if units_allotted is not None:
        if units_allotted <= Decimal("0"):
            raise ValidationError({"units_allotted": "Units allotted must be greater than zero."})
        units = units_allotted
        effective_unit_price = (actual_amount / units).quantize(
            Decimal("0.000001"), rounding=ROUND_HALF_UP
        )
    else:
        units = (actual_amount / nav).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)
        effective_unit_price = nav

    plan = locked.sip_plan
    tx = create_transaction(
        {
            "asset": plan.asset,
            "transaction_type": Transaction.TransactionType.BUY,
            "transaction_date": execution_date,
            "quantity": units,
            "unit_price": effective_unit_price,
            "brokerage": Decimal("0.0000"),
            "taxes": Decimal("0.0000"),
            "other_charges": Decimal("0.0000"),
            "currency": plan.currency,
            "exchange_rate_to_inr": Decimal("1.000000"),
            "notes": notes.strip() or f"SIP Installment ({locked.due_date.isoformat()})",
            "external_reference": external_reference,
            "source": Transaction.Source.SIP,
        }
    )

    locked.status = SIPInstallment.Status.EXECUTED
    locked.actual_amount = actual_amount
    locked.execution_date = execution_date
    locked.nav = nav
    locked.units_allotted = units
    locked.transaction = tx
    locked.notes = notes.strip()
    locked.save()

    _refresh_plan_next_date_and_completion(plan)
    return locked


@db_transaction.atomic
def skip_installment(installment: SIPInstallment, *, notes: str = "") -> SIPInstallment:
    locked = SIPInstallment.objects.select_for_update().select_related("sip_plan").get(
        pk=installment.pk
    )
    if locked.status != SIPInstallment.Status.SCHEDULED:
        raise ValidationError({"status": f"Cannot skip installment with status '{locked.status}'."})
    locked.status = SIPInstallment.Status.SKIPPED
    locked.notes = notes.strip()
    locked.save(update_fields=["status", "notes", "updated_at"])
    _refresh_plan_next_date_and_completion(locked.sip_plan)
    return locked


@db_transaction.atomic
def fail_installment(installment: SIPInstallment, *, notes: str = "") -> SIPInstallment:
    locked = SIPInstallment.objects.select_for_update().select_related("sip_plan").get(
        pk=installment.pk
    )
    if locked.status != SIPInstallment.Status.SCHEDULED:
        raise ValidationError(
            {"status": f"Cannot mark installment with status '{locked.status}' as failed."}
        )
    locked.status = SIPInstallment.Status.FAILED
    locked.notes = notes.strip() or "Payment failed"
    locked.save(update_fields=["status", "notes", "updated_at"])
    _refresh_plan_next_date_and_completion(locked.sip_plan)
    return locked


@db_transaction.atomic
def pause_sip_plan(plan: SIPPlan) -> SIPPlan:
    if plan.status != SIPPlan.Status.ACTIVE:
        raise ValidationError({"status": f"Only ACTIVE plans can be paused (current: {plan.status})."})
    plan.status = SIPPlan.Status.PAUSED
    plan.save(update_fields=["status", "updated_at"])
    return plan


@db_transaction.atomic
def resume_sip_plan(plan: SIPPlan, *, horizon_months: int = 12) -> SIPPlan:
    if plan.status != SIPPlan.Status.PAUSED:
        raise ValidationError({"status": f"Only PAUSED plans can be resumed (current: {plan.status})."})
    plan.status = SIPPlan.Status.ACTIVE
    plan.save(update_fields=["status", "updated_at"])
    generate_installments_for_plan(plan, horizon_months=horizon_months)
    plan.refresh_from_db()
    return plan


@db_transaction.atomic
def cancel_sip_plan(plan: SIPPlan) -> SIPPlan:
    if plan.status in (SIPPlan.Status.CANCELLED, SIPPlan.Status.COMPLETED):
        raise ValidationError({"status": f"SIP plan is already {plan.status}."})
    plan.status = SIPPlan.Status.CANCELLED
    plan.next_installment_date = None
    plan.save(update_fields=["status", "next_installment_date", "updated_at"])
    return plan
