from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from django.db import transaction as db_transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from market_data.models import MarketPrice
from market_data.providers.base import ProviderError
from market_data.providers.mfapi_provider import MFapiProvider
from mutual_funds.models import MutualFundScheme
from .models import SIPInstallment, SIPPlan
from .services import (
    execute_installment,
    fail_installment,
    generate_installments_for_plan,
    skip_installment,
)

HOLIDAY_LOOKAHEAD_DAYS = 7


def sync_historical_navs_for_scheme(scheme: MutualFundScheme) -> tuple[int, str | None]:
    """
    Fetch historical NAVs from MFapi.in for a scheme and idempotently store them in MarketPrice.
    Never overwrites existing MANUAL entries or deletes historical NAVs.
    Returns (inserted_count, warning_message_or_None).
    """
    provider = MFapiProvider()
    try:
        nav_items = provider.get_historical_nav(scheme.scheme_code)
    except ProviderError as exc:
        return 0, f"Historical NAV fetch warning ({exc.code}): {exc.message}"

    existing_dates = set(
        MarketPrice.objects.filter(asset=scheme.asset, data_source="MFAPI").values_list(
            "price_date", flat=True
        )
    )
    to_create: list[MarketPrice] = []
    seen_batch: set[date] = set()

    for item in nav_items:
        if item.nav <= Decimal("0"):
            continue
        if item.nav_date in existing_dates or item.nav_date in seen_batch:
            continue
        seen_batch.add(item.nav_date)
        to_create.append(
            MarketPrice(
                asset=scheme.asset,
                price_date=item.nav_date,
                price=item.nav,
                currency=MarketPrice.Currency.INR,
                data_source="MFAPI",
                data_type=MarketPrice.DataType.END_OF_DAY,
                data_status=MarketPrice.DataStatus.VALID,
            )
        )

    if to_create:
        MarketPrice.objects.bulk_create(to_create, ignore_conflicts=True)
    return len(to_create), None


def _pick_preferred_price(qs) -> MarketPrice | None:
    """
    Pick the highest-priority valid (>0) MarketPrice from a queryset:
    MANUAL > MFAPI > CALCULATED_FROM_UNITS > other sources, then newest fetched_at.
    """
    rows = list(
        qs.filter(data_status=MarketPrice.DataStatus.VALID, price__gt=Decimal("0")).order_by(
            "-fetched_at"
        )
    )
    if not rows:
        return None
    priority = {
        "MANUAL": 0,
        "MFAPI": 1,
        "STATEMENT_NAV": 2,
        "CALCULATED_FROM_UNITS": 3,
    }
    rows.sort(key=lambda r: priority.get(r.data_source, 4))
    return rows[0]


def match_nav_for_date(asset_id, target_date: date) -> dict[str, Any]:
    """
    Match an installment due_date to its applicable NAV:
    1. Exact match on target_date (preferring MANUAL > MFAPI > CALCULATED_FROM_UNITS).
    2. Next available trading day within HOLIDAY_LOOKAHEAD_DAYS (weekend/holiday allotment).
    Never substitutes the latest NAV or zero when historical NAV is missing.
    """
    exact = _pick_preferred_price(
        MarketPrice.objects.filter(asset_id=asset_id, price_date=target_date)
    )
    if exact is not None:
        return {
            "nav": str(exact.price),
            "nav_observation_date": exact.price_date.isoformat(),
            "nav_source": exact.data_source,
            "allotment_date": exact.price_date.isoformat(),
            "nav_status": "EXACT",
        }

    window_end = target_date + timedelta(days=HOLIDAY_LOOKAHEAD_DAYS)
    shifted_qs = MarketPrice.objects.filter(
        asset_id=asset_id,
        price_date__gt=target_date,
        price_date__lte=window_end,
        data_status=MarketPrice.DataStatus.VALID,
        price__gt=Decimal("0"),
    ).order_by("price_date")
    first_shifted = shifted_qs.first()
    if first_shifted is not None:
        shifted = _pick_preferred_price(
            MarketPrice.objects.filter(asset_id=asset_id, price_date=first_shifted.price_date)
        ) or first_shifted
        return {
            "nav": str(shifted.price),
            "nav_observation_date": shifted.price_date.isoformat(),
            "nav_source": shifted.data_source,
            "allotment_date": shifted.price_date.isoformat(),
            "nav_status": "HOLIDAY_SHIFTED",
        }

    return {
        "nav": None,
        "nav_observation_date": None,
        "nav_source": None,
        "allotment_date": target_date.isoformat(),
        "nav_status": "MISSING",
    }


def preview_historical_reconciliation(
    plan: SIPPlan,
    *,
    fetch_remote_nav: bool = True,
) -> dict[str, Any]:
    """
    Generate any missing historical/upcoming SCHEDULED installments for the SIPPlan,
    optionally fetch historical NAVs from MFapi.in, and return a reconciliation preview.
    Does NOT create any BUY transactions.
    """
    scheme = MutualFundScheme.objects.filter(asset=plan.asset).select_related("asset").first()
    if scheme is None:
        raise ValidationError({"scheme": "Mutual fund scheme not found for this SIP asset."})

    # Ensure installments from start_date exist as SCHEDULED (idempotent)
    if plan.status == SIPPlan.Status.ACTIVE:
        generate_installments_for_plan(plan, horizon_months=12)

    nav_inserted = 0
    nav_warning = None
    if fetch_remote_nav:
        nav_inserted, nav_warning = sync_historical_navs_for_scheme(scheme)

    today = timezone.localdate()
    historical_installments = list(
        plan.installments.filter(due_date__lte=today).order_by("due_date")
    )

    rows: list[dict[str, Any]] = []
    for inst in historical_installments:
        if inst.status == SIPInstallment.Status.EXECUTED:
            rows.append(
                {
                    "installment_id": str(inst.id),
                    "due_date": inst.due_date.isoformat(),
                    "status": inst.status,
                    "is_historical": True,
                    "expected_amount": str(inst.expected_amount),
                    "actual_amount": str(inst.actual_amount or inst.expected_amount),
                    "execution_date": inst.execution_date.isoformat()
                    if inst.execution_date
                    else inst.due_date.isoformat(),
                    "nav": str(inst.nav) if inst.nav is not None else None,
                    "nav_observation_date": inst.execution_date.isoformat()
                    if inst.execution_date
                    else None,
                    "nav_source": "LEDGER",
                    "nav_status": "EXECUTED",
                    "calculated_units": str(inst.units_allotted)
                    if inst.units_allotted is not None
                    else None,
                    "transaction_id": str(inst.transaction_id) if inst.transaction_id else None,
                    "notes": inst.notes,
                }
            )
            continue

        nav_match = match_nav_for_date(plan.asset_id, inst.due_date)
        calc_units = None
        if nav_match["nav"] is not None:
            nav_dec = Decimal(nav_match["nav"])
            if nav_dec > Decimal("0"):
                calc_units = str(
                    (inst.expected_amount / nav_dec).quantize(
                        Decimal("0.000001"), rounding=ROUND_HALF_UP
                    )
                )

        rows.append(
            {
                "installment_id": str(inst.id),
                "due_date": inst.due_date.isoformat(),
                "status": inst.status,
                "is_historical": True,
                "expected_amount": str(inst.expected_amount),
                "actual_amount": str(inst.expected_amount),
                "execution_date": nav_match["allotment_date"],
                "nav": nav_match["nav"],
                "nav_observation_date": nav_match["nav_observation_date"],
                "nav_source": nav_match["nav_source"],
                "nav_status": nav_match["nav_status"],
                "calculated_units": calc_units,
                "transaction_id": None,
                "notes": inst.notes,
            }
        )

    return {
        "sip_plan_id": str(plan.id),
        "scheme_code": scheme.scheme_code,
        "scheme_name": scheme.asset.name,
        "nav_records_fetched": nav_inserted,
        "nav_warning": nav_warning,
        "total_historical_installments": len(rows),
        "pending_reconciliation_count": sum(1 for r in rows if r["status"] == "SCHEDULED"),
        "rows": rows,
    }


@db_transaction.atomic
def confirm_historical_reconciliation(
    plan: SIPPlan,
    items: list[dict[str, Any]],
) -> dict[str, Any]:
    """
    Atomically reconcile confirmed historical installments:
    - EXECUTE: creates exactly one BUY Transaction (source='SIP') via execute_installment,
      optionally storing a manual NAV entry if no MarketPrice exists on execution_date.
    - SKIP: marks SCHEDULED installment as SKIPPED (no transaction).
    - FAIL: marks SCHEDULED installment as FAILED (no transaction).
    Idempotent: already EXECUTED installments or linked transactions are never duplicated.
    """
    if not items:
        raise ValidationError({"items": "No reconciliation items supplied."})

    executed = 0
    skipped = 0
    failed = 0
    already_processed = 0

    for item in items:
        inst_id = item.get("installment_id")
        action = str(item.get("action") or "").strip().upper()
        if action not in ("EXECUTE", "SKIP", "FAIL"):
            raise ValidationError(
                {"action": f"Invalid reconciliation action '{action}' for installment {inst_id}."}
            )

        inst = SIPInstallment.objects.select_for_update().filter(
            pk=inst_id, sip_plan=plan
        ).first()
        if inst is None:
            raise ValidationError({"installment_id": f"Installment {inst_id} not found for this SIP."})

        if inst.status != SIPInstallment.Status.SCHEDULED or inst.transaction_id is not None:
            already_processed += 1
            continue

        notes = str(item.get("notes") or "")

        if action == "EXECUTE":
            exec_date = item.get("execution_date")
            actual_amount = item.get("actual_amount")
            nav = item.get("nav")
            units_override = item.get("units_allotted")

            if not exec_date or actual_amount is None or nav is None:
                raise ValidationError(
                    {
                        "detail": (
                            f"Installment {inst.due_date.isoformat()} requires execution_date, "
                            "actual_amount, and nav to execute."
                        )
                    }
                )

            existing_best = _pick_preferred_price(
                MarketPrice.objects.filter(asset=plan.asset, price_date=exec_date)
            )
            if existing_best is None or Decimal(str(nav)) != existing_best.price:
                MarketPrice.objects.update_or_create(
                    asset=plan.asset,
                    price_date=exec_date,
                    data_source="MANUAL",
                    defaults={
                        "price": nav,
                        "currency": plan.currency,
                        "data_type": MarketPrice.DataType.END_OF_DAY,
                        "data_status": MarketPrice.DataStatus.VALID,
                    },
                )

            execute_installment(
                inst,
                execution_date=exec_date,
                actual_amount=actual_amount,
                nav=nav,
                units_allotted=units_override,
                notes=notes,
            )
            executed += 1

        elif action == "SKIP":
            skip_installment(inst, notes=notes)
            skipped += 1

        elif action == "FAIL":
            fail_installment(inst, notes=notes)
            failed += 1

    return {
        "sip_plan_id": str(plan.id),
        "executed_count": executed,
        "skipped_count": skipped,
        "failed_count": failed,
        "already_processed_count": already_processed,
    }
