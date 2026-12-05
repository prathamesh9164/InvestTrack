import csv
import io
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

from django.db import transaction as db_transaction
from rest_framework.exceptions import ValidationError

from assets.models import Asset
from market_data.models import MarketPrice
from portfolio.services.portfolio_engine import get_holding_detail
from transactions.models import Transaction
from transactions.services import create_transaction
from .models import MutualFundScheme

NAV_CSV_HEADERS = ["scheme_code", "nav_date", "nav"]


@db_transaction.atomic
def create_mutual_fund_scheme(
    *,
    scheme_name: str,
    scheme_code: str,
    fund_house: str,
    category: str = MutualFundScheme.Category.EQUITY,
    plan_type: str = MutualFundScheme.PlanType.DIRECT,
    option_type: str = MutualFundScheme.OptionType.GROWTH,
    status: str = MutualFundScheme.Status.ACTIVE,
    isin: str | None = None,
) -> MutualFundScheme:
    """Create a MutualFundScheme and its underlying Asset atomically without duplicates."""
    clean_code = scheme_code.strip().upper()
    clean_name = scheme_name.strip()
    clean_house = fund_house.strip()
    clean_isin = isin.strip().upper() if isin else None
    if clean_isin == "":
        clean_isin = None

    if not clean_code:
        raise ValidationError({"scheme_code": "Scheme code is required."})
    if not clean_name:
        raise ValidationError({"scheme_name": "Scheme name is required."})
    if not clean_house:
        raise ValidationError({"fund_house": "Fund house / AMC is required."})

    if MutualFundScheme.objects.filter(scheme_code__iexact=clean_code).exists():
        raise ValidationError(
            {"scheme_code": f"A mutual fund scheme with code '{clean_code}' already exists."}
        )

    if Asset.objects.filter(
        market=Asset.Market.INDIA, exchange="AMFI", symbol__iexact=clean_code
    ).exists():
        raise ValidationError(
            {"scheme_code": f"An asset with symbol '{clean_code}' already exists."}
        )

    if clean_isin and Asset.objects.filter(isin=clean_isin).exists():
        raise ValidationError(
            {"isin": f"An asset with ISIN '{clean_isin}' already exists."}
        )

    asset = Asset.objects.create(
        name=clean_name,
        asset_type=Asset.AssetType.MUTUAL_FUND,
        market=Asset.Market.INDIA,
        exchange="AMFI",
        symbol=clean_code,
        currency=Asset.Currency.INR,
        isin=clean_isin,
        external_identifier=clean_code,
        is_active=(status == MutualFundScheme.Status.ACTIVE),
    )

    return MutualFundScheme.objects.create(
        asset=asset,
        scheme_code=clean_code,
        fund_house=clean_house,
        category=category,
        plan_type=plan_type,
        option_type=option_type,
        status=status,
    )


@db_transaction.atomic
def update_mutual_fund_scheme(
    scheme: MutualFundScheme,
    data: dict[str, Any],
) -> MutualFundScheme:
    """Update mutual fund scheme metadata and keep its Asset record in sync."""
    asset = scheme.asset

    if "scheme_name" in data:
        asset.name = data["scheme_name"].strip()
    if "isin" in data:
        isin_val = data["isin"].strip().upper() if data["isin"] else None
        if isin_val and Asset.objects.filter(isin=isin_val).exclude(pk=asset.pk).exists():
            raise ValidationError({"isin": "Another asset already uses this ISIN."})
        asset.isin = isin_val or None
    if "status" in data:
        scheme.status = data["status"]
        asset.is_active = scheme.status == MutualFundScheme.Status.ACTIVE

    for field in ("fund_house", "category", "plan_type", "option_type"):
        if field in data:
            setattr(scheme, field, data[field])

    asset.save()
    scheme.save()
    return scheme


@db_transaction.atomic
def record_lump_sum_purchase(
    scheme: MutualFundScheme,
    *,
    investment_date: date,
    investment_amount: Decimal,
    nav: Decimal,
    units_allotted: Decimal | None = None,
    charges: Decimal = Decimal("0.00"),
    notes: str = "",
) -> Transaction:
    """
    Record a mutual fund lump-sum purchase as a BUY transaction in the ledger.
    Units = Investment Amount / NAV unless manually corrected.
    """
    if investment_amount <= Decimal("0"):
        raise ValidationError({"investment_amount": "Investment amount must be greater than zero."})
    if nav <= Decimal("0"):
        raise ValidationError({"nav": "NAV must be greater than zero."})
    if charges < Decimal("0"):
        raise ValidationError({"charges": "Transaction charges cannot be negative."})

    if units_allotted is not None:
        if units_allotted <= Decimal("0"):
            raise ValidationError({"units_allotted": "Units allotted must be greater than zero."})
        units = units_allotted
        effective_unit_price = (investment_amount / units).quantize(
            Decimal("0.000001"), rounding=ROUND_HALF_UP
        )
    else:
        units = (investment_amount / nav).quantize(
            Decimal("0.000001"), rounding=ROUND_HALF_UP
        )
        effective_unit_price = nav

    return create_transaction(
        {
            "asset": scheme.asset,
            "transaction_type": Transaction.TransactionType.BUY,
            "transaction_date": investment_date,
            "quantity": units,
            "unit_price": effective_unit_price,
            "brokerage": Decimal("0.0000"),
            "taxes": Decimal("0.0000"),
            "other_charges": charges,
            "currency": Transaction.Currency.INR,
            "exchange_rate_to_inr": Decimal("1.000000"),
            "notes": notes,
            "source": Transaction.Source.MANUAL,
        }
    )


@db_transaction.atomic
def record_redemption(
    scheme: MutualFundScheme,
    *,
    redemption_date: date,
    units_redeemed: Decimal,
    redemption_nav: Decimal,
    charges: Decimal = Decimal("0.00"),
    notes: str = "",
) -> Transaction:
    """
    Record a mutual fund redemption as a SELL transaction in the ledger.
    Chronological validation prevents redeeming more units than available.
    """
    if units_redeemed <= Decimal("0"):
        raise ValidationError({"units_redeemed": "Units redeemed must be greater than zero."})
    if redemption_nav <= Decimal("0"):
        raise ValidationError({"redemption_nav": "Redemption NAV must be greater than zero."})
    if charges < Decimal("0"):
        raise ValidationError({"charges": "Charges cannot be negative."})

    return create_transaction(
        {
            "asset": scheme.asset,
            "transaction_type": Transaction.TransactionType.SELL,
            "transaction_date": redemption_date,
            "quantity": units_redeemed,
            "unit_price": redemption_nav,
            "brokerage": Decimal("0.0000"),
            "taxes": Decimal("0.0000"),
            "other_charges": charges,
            "currency": Transaction.Currency.INR,
            "exchange_rate_to_inr": Decimal("1.000000"),
            "notes": notes,
            "source": Transaction.Source.MANUAL,
        }
    )


def add_nav_entry(
    scheme: MutualFundScheme,
    *,
    nav_date: date,
    nav_value: Decimal,
    source: str = "MANUAL",
) -> MarketPrice:
    """Insert a unique NAV record for (scheme, nav_date, source) into MarketPrice."""
    if nav_value <= Decimal("0"):
        raise ValidationError({"nav": "NAV value must be greater than zero."})

    clean_source = (source or "MANUAL").strip().upper()
    if MarketPrice.objects.filter(
        asset=scheme.asset, price_date=nav_date, data_source=clean_source
    ).exists():
        raise ValidationError(
            {
                "nav_date": (
                    f"NAV for {scheme.scheme_code} on {nav_date.isoformat()} "
                    f"from {clean_source} already exists."
                )
            }
        )

    return MarketPrice.objects.create(
        asset=scheme.asset,
        price_date=nav_date,
        price=nav_value,
        currency=scheme.asset.currency,
        data_source=clean_source,
        data_type=MarketPrice.DataType.END_OF_DAY,
        data_status=MarketPrice.DataStatus.VALID,
    )


def preview_nav_csv(uploaded_file) -> dict[str, Any]:
    """Validate a CSV file of mutual fund NAVs (scheme_code, nav_date, nav, source)."""
    raw_bytes = uploaded_file.read()
    if not raw_bytes:
        raise ValidationError({"file": "Uploaded NAV CSV file is empty."})

    try:
        decoded = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        decoded = raw_bytes.decode("latin-1")

    reader = csv.DictReader(io.StringIO(decoded))
    headers = [h.strip() for h in (reader.fieldnames or []) if h]
    missing = [h for h in NAV_CSV_HEADERS if h not in headers]
    if missing:
        raise ValidationError(
            {"file": f"Missing required CSV columns: {', '.join(missing)}"}
        )

    schemes_by_code = {
        s.scheme_code.upper(): s
        for s in MutualFundScheme.objects.select_related("asset").all()
    }
    seen_in_file: set[tuple[str, str]] = set()
    rows: list[dict[str, Any]] = []
    valid_count = 0
    invalid_count = 0
    duplicate_count = 0

    for idx, raw in enumerate(reader, start=2):
        errors: list[str] = []
        code = str(raw.get("scheme_code") or "").strip().upper()
        date_str = str(raw.get("nav_date") or "").strip()
        nav_str = str(raw.get("nav") or "").strip()
        source = str(raw.get("source") or "CSV_IMPORT").strip().upper()

        scheme = schemes_by_code.get(code)
        if not code:
            errors.append("scheme_code is required.")
        elif scheme is None:
            errors.append(f"Unknown mutual fund scheme_code '{code}'.")

        parsed_date: date | None = None
        try:
            parsed_date = datetime.strptime(date_str, "%Y-%m-%d").date()
        except ValueError:
            errors.append("nav_date must be in YYYY-MM-DD format.")

        parsed_nav = Decimal("0")
        try:
            parsed_nav = Decimal(nav_str)
            if parsed_nav <= Decimal("0"):
                errors.append("nav must be greater than zero.")
        except (InvalidOperation, ValueError):
            errors.append("nav must be a valid decimal number.")

        is_duplicate = False
        if not errors and scheme is not None and parsed_date is not None:
            key = (code, parsed_date.isoformat())
            if key in seen_in_file or MarketPrice.objects.filter(
                asset=scheme.asset, price_date=parsed_date
            ).exists():
                is_duplicate = True
                duplicate_count += 1
            else:
                seen_in_file.add(key)

        if errors:
            row_status = "INVALID"
            invalid_count += 1
        elif is_duplicate:
            row_status = "DUPLICATE"
        else:
            row_status = "VALID"
            valid_count += 1

        rows.append(
            {
                "row_number": idx,
                "status": row_status,
                "errors": errors,
                "scheme_code": code,
                "scheme_id": str(scheme.id) if scheme else None,
                "nav_date": parsed_date.isoformat() if parsed_date else date_str,
                "nav": str(parsed_nav) if not errors else nav_str,
                "source": source or "CSV_IMPORT",
            }
        )

    return {
        "total_rows": len(rows),
        "valid_rows_count": valid_count,
        "invalid_rows_count": invalid_count,
        "duplicate_rows_count": duplicate_count,
        "rows": rows,
    }


@db_transaction.atomic
def confirm_nav_csv(rows: list[dict[str, Any]]) -> dict[str, int]:
    """Persist validated non-duplicate NAV rows into MarketPrice."""
    schemes_by_code = {
        s.scheme_code.upper(): s
        for s in MutualFundScheme.objects.select_related("asset").all()
    }
    imported = 0
    skipped = 0

    for row in rows:
        if row.get("status") != "VALID":
            skipped += 1
            continue
        scheme = schemes_by_code.get(str(row.get("scheme_code") or "").upper())
        if scheme is None:
            skipped += 1
            continue
        nav_date = datetime.strptime(row["nav_date"], "%Y-%m-%d").date()
        nav_val = Decimal(str(row["nav"]))
        if MarketPrice.objects.filter(asset=scheme.asset, price_date=nav_date).exists():
            skipped += 1
            continue
        MarketPrice.objects.create(
            asset=scheme.asset,
            price_date=nav_date,
            price=nav_val,
            currency=MarketPrice.Currency.INR,
            data_source=str(row.get("source") or "CSV_IMPORT").upper(),
        )
        imported += 1

    return {"imported_count": imported, "skipped_count": skipped}


def build_scheme_with_portfolio_metrics(scheme: MutualFundScheme) -> dict[str, Any]:
    """Attach Step 3 Portfolio Engine holding metrics to a MutualFundScheme."""
    detail = get_holding_detail(scheme.asset_id)
    holding = detail["holding"]
    return {
        "id": str(scheme.id),
        "asset_id": str(scheme.asset_id),
        "scheme_name": scheme.asset.name,
        "scheme_code": scheme.scheme_code,
        "isin": scheme.asset.isin,
        "fund_house": scheme.fund_house,
        "category": scheme.category,
        "market": scheme.asset.market,
        "currency": scheme.asset.currency,
        "plan_type": scheme.plan_type,
        "option_type": scheme.option_type,
        "status": scheme.status,
        "created_at": scheme.created_at.isoformat(),
        "updated_at": scheme.updated_at.isoformat(),
        "holding": holding,
        "breakdown": detail["breakdown"],
    }
