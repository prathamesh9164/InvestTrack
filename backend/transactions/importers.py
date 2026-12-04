import csv
import hashlib
import io
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from django.db import transaction as db_transaction
from django.utils import timezone
from openpyxl import load_workbook
from rest_framework.exceptions import ValidationError

from assets.models import Asset
from .models import ImportBatch, Transaction, TransactionAudit
from .services import (
    LedgerEntry,
    _load_asset_ledger_entries,
    serialize_transaction_snapshot,
    validate_chronological_sequence,
)

TEMPLATE_HEADERS = [
    "asset_name",
    "asset_symbol",
    "asset_category",
    "market",
    "transaction_type",
    "transaction_date",
    "quantity",
    "unit_price",
    "currency",
    "brokerage",
    "taxes",
    "other_charges",
    "exchange_rate_to_inr",
    "notes",
]


def generate_csv_template() -> str:
    """Return a standard InvestTrack CSV template with sample rows."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(TEMPLATE_HEADERS)
    writer.writerow(
        [
            "Tata Consultancy Services Ltd",
            "TCS",
            "STOCK",
            "INDIA",
            "BUY",
            "2026-01-15",
            "10",
            "4150.50",
            "INR",
            "20.00",
            "45.25",
            "0.00",
            "1.000000",
            "Sample NSE equity purchase",
        ]
    )
    writer.writerow(
        [
            "Apple Inc",
            "AAPL",
            "STOCK",
            "US",
            "BUY",
            "2026-01-20",
            "2.5",
            "228.40",
            "USD",
            "0.00",
            "0.00",
            "0.00",
            "85.500000",
            "Sample US fractional purchase",
        ]
    )
    return buffer.getvalue()


def _parse_decimal(raw: Any, field_name: str, *, default: Decimal | None = None) -> Decimal:
    text = str(raw).strip() if raw is not None else ""
    if not text:
        if default is not None:
            return default
        raise ValueError(f"{field_name} is required.")
    try:
        return Decimal(text)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"{field_name} must be a valid decimal number.") from exc


def _parse_date(raw: Any) -> date:
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, date):
        return raw
    text = str(raw).strip() if raw is not None else ""
    if not text:
        raise ValueError("transaction_date is required.")
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValueError("transaction_date must be a valid date (YYYY-MM-DD).")


def _read_uploaded_rows(uploaded_file) -> tuple[str, str, list[str], list[dict[str, Any]]]:
    filename = getattr(uploaded_file, "name", "upload.csv")
    lower_name = filename.lower()
    raw_bytes = uploaded_file.read()
    if not raw_bytes:
        raise ValidationError({"file": "Uploaded file is empty."})

    file_hash = hashlib.sha256(raw_bytes).hexdigest()

    if lower_name.endswith(".csv"):
        import_type = ImportBatch.ImportType.CSV
        try:
            decoded = raw_bytes.decode("utf-8-sig")
        except UnicodeDecodeError:
            decoded = raw_bytes.decode("latin-1")
        reader = csv.DictReader(io.StringIO(decoded))
        headers = [h.strip() for h in (reader.fieldnames or []) if h]
        rows = [
            {str(k).strip(): v for k, v in row.items() if k is not None}
            for row in reader
        ]
        return import_type, file_hash, headers, rows

    if lower_name.endswith(".xlsx"):
        import_type = ImportBatch.ImportType.EXCEL
        try:
            wb = load_workbook(filename=io.BytesIO(raw_bytes), read_only=True, data_only=True)
        except Exception as exc:
            raise ValidationError({"file": f"Invalid XLSX file: {exc}"}) from exc
        sheet = wb.active
        all_rows = list(sheet.iter_rows(values_only=True))
        if not all_rows:
            raise ValidationError({"file": "Excel worksheet is empty."})
        headers = [str(cell).strip() if cell is not None else "" for cell in all_rows[0]]
        rows = []
        for row_values in all_rows[1:]:
            if all(cell is None or str(cell).strip() == "" for cell in row_values):
                continue
            row_dict = {
                headers[idx]: (row_values[idx] if idx < len(row_values) else "")
                for idx in range(len(headers))
                if headers[idx]
            }
            rows.append(row_dict)
        wb.close()
        return import_type, file_hash, [h for h in headers if h], rows

    if lower_name.endswith(".xls"):
        raise ValidationError(
            {"file": "Legacy .xls format requires conversion to .xlsx or .csv."}
        )

    raise ValidationError({"file": "Unsupported file format. Please upload a .csv or .xlsx file."})


def _validate_headers(headers: list[str]) -> None:
    missing = [col for col in TEMPLATE_HEADERS if col not in headers]
    if missing:
        raise ValidationError(
            {
                "file": (
                    "Missing required columns: "
                    + ", ".join(missing)
                    + ". Download the InvestTrack CSV template for the expected format."
                )
            }
        )


def _match_asset(market: str, symbol: str, asset_name: str) -> Asset | None:
    by_symbol = Asset.objects.filter(market=market, symbol__iexact=symbol).first()
    if by_symbol:
        return by_symbol
    return Asset.objects.filter(market=market, name__iexact=asset_name).first()


def _is_existing_duplicate(
    asset: Asset | None,
    tx_date: date,
    tx_type: str,
    quantity: Decimal,
    unit_price: Decimal,
) -> bool:
    if asset is None:
        return False
    return Transaction.objects.filter(
        asset=asset,
        is_deleted=False,
        transaction_date=tx_date,
        transaction_type=tx_type,
        quantity=quantity,
        unit_price=unit_price,
    ).exists()


def preview_import(uploaded_file) -> dict[str, Any]:
    """Parse and validate a CSV/XLSX upload without persisting transactions."""
    filename = getattr(uploaded_file, "name", "upload.csv")
    import_type, file_hash, headers, raw_rows = _read_uploaded_rows(uploaded_file)
    _validate_headers(headers)

    if not raw_rows:
        raise ValidationError({"file": "The uploaded file contains no transaction rows."})

    already_imported = ImportBatch.objects.filter(
        file_hash=file_hash,
        status__in=[ImportBatch.Status.COMPLETED, ImportBatch.Status.PARTIAL],
    ).exists()

    seen_in_file: set[tuple[str, str, str, str, str, str]] = set()
    staged_entries_by_asset_key: dict[tuple[str, str], list[LedgerEntry]] = {}
    parsed_rows: list[dict[str, Any]] = []

    valid_count = 0
    invalid_count = 0
    duplicate_count = 0

    for idx, raw in enumerate(raw_rows, start=2):
        row_errors: list[str] = []

        asset_name = str(raw.get("asset_name") or "").strip()
        asset_symbol = str(raw.get("asset_symbol") or "").strip().upper()
        asset_category = str(raw.get("asset_category") or "").strip().upper()
        market = str(raw.get("market") or "").strip().upper()
        tx_type = str(raw.get("transaction_type") or "").strip().upper()
        currency = str(raw.get("currency") or "").strip().upper()
        notes = str(raw.get("notes") or "").strip()

        if not asset_name:
            row_errors.append("asset_name is required.")
        if not asset_symbol:
            row_errors.append("asset_symbol is required.")
        if asset_category not in Asset.AssetType.values:
            row_errors.append(
                f"asset_category must be one of {', '.join(Asset.AssetType.values)}."
            )
        if market not in Asset.Market.values:
            row_errors.append(f"market must be one of {', '.join(Asset.Market.values)}.")
        if tx_type not in Transaction.TransactionType.values:
            row_errors.append("transaction_type must be BUY or SELL.")
        if currency not in Transaction.Currency.values:
            row_errors.append("currency must be INR or USD.")
        elif market == Asset.Market.INDIA and currency != Asset.Currency.INR:
            row_errors.append("INDIA market assets must use INR currency.")
        elif market == Asset.Market.US and currency != Asset.Currency.USD:
            row_errors.append("US market assets must use USD currency.")

        tx_date: date | None = None
        try:
            tx_date = _parse_date(raw.get("transaction_date"))
        except ValueError as exc:
            row_errors.append(str(exc))

        quantity = Decimal("0")
        unit_price = Decimal("0")
        brokerage = Decimal("0")
        taxes = Decimal("0")
        other_charges = Decimal("0")
        fx_rate = Decimal("1")

        try:
            quantity = _parse_decimal(raw.get("quantity"), "quantity")
            if quantity <= Decimal("0"):
                row_errors.append("quantity must be greater than zero.")
        except ValueError as exc:
            row_errors.append(str(exc))

        try:
            unit_price = _parse_decimal(raw.get("unit_price"), "unit_price")
            if unit_price <= Decimal("0"):
                row_errors.append("unit_price must be greater than zero.")
        except ValueError as exc:
            row_errors.append(str(exc))

        for charge_name in ("brokerage", "taxes", "other_charges"):
            try:
                val = _parse_decimal(raw.get(charge_name), charge_name, default=Decimal("0"))
                if val < Decimal("0"):
                    row_errors.append(f"{charge_name} cannot be negative.")
                if charge_name == "brokerage":
                    brokerage = val
                elif charge_name == "taxes":
                    taxes = val
                else:
                    other_charges = val
            except ValueError as exc:
                row_errors.append(str(exc))

        try:
            default_fx = Decimal("1.000000") if currency == "INR" else None
            fx_rate = _parse_decimal(
                raw.get("exchange_rate_to_inr"),
                "exchange_rate_to_inr",
                default=default_fx,
            )
            if fx_rate <= Decimal("0"):
                row_errors.append("exchange_rate_to_inr must be positive.")
        except ValueError as exc:
            row_errors.append(str(exc))

        matched_asset = (
            _match_asset(market, asset_symbol, asset_name)
            if market and asset_symbol
            else None
        )
        if matched_asset and currency and matched_asset.currency != currency:
            row_errors.append(
                f"Currency ({currency}) does not match existing asset currency ({matched_asset.currency})."
            )

        is_duplicate = False
        if not row_errors and tx_date is not None:
            sig = (
                market,
                asset_symbol,
                tx_date.isoformat(),
                tx_type,
                str(quantity.normalize()),
                str(unit_price.normalize()),
            )
            if sig in seen_in_file or _is_existing_duplicate(
                matched_asset, tx_date, tx_type, quantity, unit_price
            ):
                is_duplicate = True
                duplicate_count += 1
            else:
                seen_in_file.add(sig)

        # Simulate chronological holdings validation for valid non-duplicate rows
        if not row_errors and not is_duplicate and tx_date is not None:
            asset_key = (market, asset_symbol)
            if asset_key not in staged_entries_by_asset_key:
                staged_entries_by_asset_key[asset_key] = (
                    _load_asset_ledger_entries(matched_asset) if matched_asset else []
                )
            candidate_entries = list(staged_entries_by_asset_key[asset_key])
            candidate_entries.append(
                LedgerEntry(
                    tx_id=None,
                    transaction_date=tx_date,
                    transaction_type=tx_type,
                    quantity=quantity,
                    created_at=timezone.now(),
                )
            )
            try:
                validate_chronological_sequence(candidate_entries)
                staged_entries_by_asset_key[asset_key] = candidate_entries
            except ValidationError as exc:
                detail = exc.detail
                if isinstance(detail, dict) and "quantity" in detail:
                    row_errors.append(str(detail["quantity"]))
                else:
                    row_errors.append("Chronological holdings validation failed.")

        row_status = "VALID"
        if row_errors:
            row_status = "INVALID"
            invalid_count += 1
        elif is_duplicate:
            row_status = "DUPLICATE"
        else:
            valid_count += 1

        parsed_rows.append(
            {
                "row_number": idx,
                "status": row_status,
                "errors": row_errors,
                "is_duplicate": is_duplicate,
                "matched_asset_id": str(matched_asset.id) if matched_asset else None,
                "asset_will_be_created": matched_asset is None and not row_errors,
                "asset_name": asset_name,
                "asset_symbol": asset_symbol,
                "asset_category": asset_category,
                "market": market,
                "transaction_type": tx_type,
                "transaction_date": tx_date.isoformat() if tx_date else str(raw.get("transaction_date") or ""),
                "quantity": str(quantity) if not row_errors else str(raw.get("quantity") or ""),
                "unit_price": str(unit_price) if not row_errors else str(raw.get("unit_price") or ""),
                "currency": currency,
                "brokerage": str(brokerage),
                "taxes": str(taxes),
                "other_charges": str(other_charges),
                "exchange_rate_to_inr": str(fx_rate),
                "notes": notes,
            }
        )

    return {
        "filename": filename,
        "import_type": import_type,
        "file_hash": file_hash,
        "already_imported": already_imported,
        "total_rows": len(parsed_rows),
        "valid_rows_count": valid_count,
        "invalid_rows_count": invalid_count,
        "duplicate_rows_count": duplicate_count,
        "rows": parsed_rows,
    }


@db_transaction.atomic
def confirm_import(payload: dict[str, Any]) -> ImportBatch:
    """
    Persist validated non-duplicate rows inside a database transaction
    and record an ImportBatch + TransactionAudit trail.
    """
    filename = str(payload.get("filename") or "import.csv")
    import_type = str(payload.get("import_type") or ImportBatch.ImportType.CSV)
    file_hash = str(payload.get("file_hash") or "")
    rows = payload.get("rows") or []

    if not rows:
        raise ValidationError({"rows": "No rows supplied for import confirmation."})

    batch = ImportBatch.objects.create(
        filename=filename,
        import_type=import_type,
        file_hash=file_hash,
        status=ImportBatch.Status.PROCESSING,
        total_rows=len(rows),
    )

    successful = 0
    failed = 0
    duplicates = 0
    error_report: list[dict[str, Any]] = []

    for row in rows:
        row_num = row.get("row_number")
        status_label = row.get("status")

        if status_label == "DUPLICATE" or row.get("is_duplicate"):
            duplicates += 1
            error_report.append(
                {
                    "row_number": row_num,
                    "status": "DUPLICATE",
                    "asset_symbol": row.get("asset_symbol"),
                    "transaction_date": row.get("transaction_date"),
                    "reasons": ["Duplicate transaction skipped."],
                }
            )
            continue

        if status_label == "INVALID" or row.get("errors"):
            failed += 1
            error_report.append(
                {
                    "row_number": row_num,
                    "status": "INVALID",
                    "asset_symbol": row.get("asset_symbol"),
                    "transaction_date": row.get("transaction_date"),
                    "reasons": row.get("errors") or ["Invalid row."],
                }
            )
            continue

        try:
            market = str(row["market"]).strip().upper()
            symbol = str(row["asset_symbol"]).strip().upper()
            name = str(row["asset_name"]).strip()
            asset_type = str(row["asset_category"]).strip().upper()
            currency = str(row["currency"]).strip().upper()
            tx_type = str(row["transaction_type"]).strip().upper()
            tx_date = _parse_date(row["transaction_date"])
            quantity = Decimal(str(row["quantity"]))
            unit_price = Decimal(str(row["unit_price"]))
            brokerage = Decimal(str(row.get("brokerage") or "0"))
            taxes = Decimal(str(row.get("taxes") or "0"))
            other_charges = Decimal(str(row.get("other_charges") or "0"))
            fx_rate = Decimal(str(row.get("exchange_rate_to_inr") or "1"))
            notes = str(row.get("notes") or "")

            asset = _match_asset(market, symbol, name)
            if asset is None:
                default_exchange = "NSE" if market == Asset.Market.INDIA else "NASDAQ"
                if asset_type == Asset.AssetType.MUTUAL_FUND:
                    default_exchange = "AMFI"
                asset = Asset.objects.create(
                    name=name,
                    asset_type=asset_type,
                    market=market,
                    exchange=default_exchange,
                    symbol=symbol,
                    currency=currency,
                )

            if _is_existing_duplicate(asset, tx_date, tx_type, quantity, unit_price):
                duplicates += 1
                error_report.append(
                    {
                        "row_number": row_num,
                        "status": "DUPLICATE",
                        "asset_symbol": symbol,
                        "transaction_date": tx_date.isoformat(),
                        "reasons": ["Duplicate transaction already exists in ledger."],
                    }
                )
                continue

            entries = _load_asset_ledger_entries(asset)
            entries.append(
                LedgerEntry(
                    tx_id=None,
                    transaction_date=tx_date,
                    transaction_type=tx_type,
                    quantity=quantity,
                    created_at=timezone.now(),
                )
            )
            validate_chronological_sequence(entries)

            tx = Transaction.objects.create(
                asset=asset,
                transaction_type=tx_type,
                transaction_date=tx_date,
                quantity=quantity,
                unit_price=unit_price,
                brokerage=brokerage,
                taxes=taxes,
                other_charges=other_charges,
                currency=currency,
                exchange_rate_to_inr=fx_rate,
                notes=notes,
                source=Transaction.Source.IMPORT,
                import_batch=batch,
            )
            TransactionAudit.objects.create(
                transaction=tx,
                action=TransactionAudit.Action.CREATE,
                old_values=None,
                new_values=serialize_transaction_snapshot(tx),
            )
            successful += 1
        except Exception as exc:
            failed += 1
            reason = str(exc.detail if hasattr(exc, "detail") else exc)
            error_report.append(
                {
                    "row_number": row_num,
                    "status": "INVALID",
                    "asset_symbol": row.get("asset_symbol"),
                    "transaction_date": row.get("transaction_date"),
                    "reasons": [reason],
                }
            )

    if successful > 0 and (failed > 0 or duplicates > 0):
        batch.status = ImportBatch.Status.PARTIAL
    elif successful > 0:
        batch.status = ImportBatch.Status.COMPLETED
    else:
        batch.status = ImportBatch.Status.FAILED

    batch.successful_rows = successful
    batch.failed_rows = failed
    batch.duplicate_rows = duplicates
    batch.error_report = error_report
    batch.save()
    return batch
