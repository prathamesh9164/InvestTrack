import csv
import hashlib
import io
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

import openpyxl
from django.db import transaction as db_transaction
from django.utils import timezone
from pypdf import PdfReader
from rest_framework.exceptions import ValidationError

from mutual_funds.models import MutualFundScheme
from market_data.models import MarketPrice
from sip.models import SIPInstallment
from sip.services import execute_installment
from transactions.models import ImportBatch, Transaction
from transactions.services import create_transaction

MAX_STATEMENT_BYTES = 10 * 1024 * 1024  # 10 MB
MAX_STATEMENT_ROWS = 5000

CANONICAL_FIELDS = [
    "amc_name",
    "scheme_name",
    "scheme_code",
    "isin",
    "folio_number",
    "transaction_date",
    "transaction_type",
    "investment_amount",
    "units_allotted",
    "nav",
    "reference_number",
    "bank_debit_amount",
]

FIELD_ALIASES: dict[str, list[str]] = {
    "amc_name": ["amc", "amc name", "fund house", "mutual fund"],
    "scheme_name": ["scheme", "scheme name", "fund name", "plan name"],
    "scheme_code": ["scheme code", "amfi code", "code"],
    "isin": ["isin", "isin code", "isin no"],
    "folio_number": ["folio", "folio no", "folio number", "account no"],
    "transaction_date": ["date", "transaction date", "txn date", "trxn date", "allotment date", "nav date"],
    "transaction_type": ["type", "transaction type", "txn type", "description", "particulars"],
    "investment_amount": [
        "amount",
        "investment amount",
        "net amount",
        "allotment amount",
        "gross amount",
        "value",
    ],
    "units_allotted": ["units", "units allotted", "unit", "allotted units", "qty", "quantity"],
    "nav": ["nav", "price", "unit price", "purchase nav", "allotment nav"],
    "reference_number": [
        "ref",
        "ref no",
        "reference",
        "reference number",
        "trxn no",
        "txn id",
        "transaction id",
        "order no",
    ],
    "bank_debit_amount": ["bank debit", "debit amount", "bank amount", "bank debit amount"],
}

DATE_FORMATS = (
    "%Y-%m-%d",
    "%d-%m-%Y",
    "%d/%m/%Y",
    "%d-%b-%Y",
    "%d %b %Y",
    "%d-%B-%Y",
    "%d %B %Y",
    "%Y/%m/%d",
    "%m/%d/%Y",
)

DISCREPANCY_TOLERANCE = Decimal("0.005")  # 0.5% tolerance for stamp duty / rounding


def _normalize_header(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.strip().lower()).strip()


def _suggest_column_mapping(headers: list[str]) -> dict[str, str]:
    mapping: dict[str, str] = {}
    used_headers: set[str] = set()
    normalized_headers = {_normalize_header(h): h for h in headers if h and h.strip()}

    # Pass 1: exact alias matches
    for field, aliases in FIELD_ALIASES.items():
        for alias in aliases:
            if alias in normalized_headers and normalized_headers[alias] not in used_headers:
                raw_h = normalized_headers[alias]
                mapping[field] = raw_h
                used_headers.add(raw_h)
                break

    # Pass 2: token-level fallback for unmapped fields/headers
    for field, aliases in FIELD_ALIASES.items():
        if field in mapping:
            continue
        for norm_h, raw_h in normalized_headers.items():
            if raw_h in used_headers:
                continue
            if any(alias == norm_h or alias in norm_h.split() for alias in aliases):
                mapping[field] = raw_h
                used_headers.add(raw_h)
                break
    return mapping


def _validate_column_mapping(mapping: dict[str, str]) -> None:
    """Reject duplicate source-column assignments across distinct canonical fields."""
    used_sources: dict[str, str] = {}
    for field, source_col in mapping.items():
        clean_col = (source_col or "").strip()
        if not clean_col:
            continue
        if clean_col in used_sources:
            other = used_sources[clean_col]
            raise ValidationError(
                {
                    "column_mapping": (
                        f"Source column '{clean_col}' cannot be mapped to both "
                        f"'{other}' and '{field}'."
                    )
                }
            )
        used_sources[clean_col] = field


def _parse_date(value: Any) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    raw = str(value).strip()
    if not raw:
        return None
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    return None


def _parse_decimal(value: Any) -> Decimal | None:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return value
    if isinstance(value, (int, float)):
        return Decimal(str(value))
    raw = str(value).strip()
    if not raw or raw in ("-", "--", "N/A", "NA", "null", "None"):
        return None
    negative = False
    if raw.startswith("(") and raw.endswith(")"):
        negative = True
        raw = raw[1:-1].strip()
    cleaned = re.sub(r"[₹$,\s]", "", raw)
    cleaned = re.sub(r"^(INR|RS\.?)", "", cleaned, flags=re.IGNORECASE).strip()
    try:
        dec = Decimal(cleaned)
        return -dec if negative else dec
    except InvalidOperation:
        return None


def _normalize_tx_type(raw: str) -> str | None:
    text = raw.strip().upper()
    if not text:
        return "BUY"
    if any(k in text for k in ("REDEMP", "REDEEM", "SELL", "SWITCH OUT", "SWO")):
        return "SELL"
    if any(
        k in text
        for k in (
            "BUY",
            "PURCHASE",
            "SIP",
            "SYSTEMATIC",
            "ALLOTMENT",
            "SWITCH IN",
            "SWI",
            "ADDITIONAL",
            "INVEST",
        )
    ):
        return "BUY"
    return None


def _parse_csv_bytes(raw_bytes: bytes) -> tuple[list[str], list[dict[str, Any]]]:
    if b"\x00" in raw_bytes or raw_bytes.startswith(b"PK\x03\x04") or raw_bytes.startswith(b"%PDF-"):
        raise ValidationError({"file": "File content is not a valid text CSV statement."})

    text = None
    for enc in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            text = raw_bytes.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise ValidationError({"file": "Unable to decode CSV file."})

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames or len([h for h in reader.fieldnames if h and h.strip()]) < 2:
        raise ValidationError({"file": "CSV file must contain a valid multi-column header row."})
    headers = [str(h).strip() for h in reader.fieldnames if h is not None]
    rows: list[dict[str, Any]] = []
    for row in reader:
        if not any(v is not None and str(v).strip() != "" for v in row.values()):
            continue
        rows.append({str(k).strip(): v for k, v in row.items() if k is not None})
        if len(rows) > MAX_STATEMENT_ROWS:
            raise ValidationError(
                {"file": f"Statement exceeds the maximum limit of {MAX_STATEMENT_ROWS} rows."}
            )
    return headers, rows


def _parse_xlsx_bytes(raw_bytes: bytes) -> tuple[list[str], list[dict[str, Any]]]:
    if not raw_bytes.startswith(b"PK\x03\x04"):
        raise ValidationError({"file": "File content is not a valid Excel (.xlsx) workbook."})

    try:
        wb = openpyxl.load_workbook(io.BytesIO(raw_bytes), data_only=True, read_only=True)
    except Exception as exc:
        raise ValidationError({"file": f"Invalid Excel (.xlsx) file: {exc}"}) from exc

    try:
        ws = wb.active
        header_idx: int | None = None
        headers: list[str] = []
        rows: list[dict[str, Any]] = []

        for idx, data_row in enumerate(ws.iter_rows(values_only=True)):
            if header_idx is None:
                non_empty = [c for c in data_row if c is not None and str(c).strip() != ""]
                if len(non_empty) >= 3:
                    header_idx = idx
                    headers = [
                        str(c).strip() if c is not None and str(c).strip() else f"Column_{i+1}"
                        for i, c in enumerate(data_row)
                    ]
                continue

            if not any(c is not None and str(c).strip() != "" for c in data_row):
                continue
            row_dict: dict[str, Any] = {}
            for i, h in enumerate(headers):
                row_dict[h] = data_row[i] if i < len(data_row) else None
            rows.append(row_dict)
            if len(rows) > MAX_STATEMENT_ROWS:
                raise ValidationError(
                    {"file": f"Statement exceeds the maximum limit of {MAX_STATEMENT_ROWS} rows."}
                )
    finally:
        wb.close()

    if header_idx is None:
        raise ValidationError({"file": "Could not locate a header row in the Excel sheet."})
    return headers, rows


def _detect_pdf_header_columns(line: str) -> list[str] | None:
    """Detect a table header line in PDF text containing Date, Amount, and Units."""
    tokens = [t.strip() for t in re.split(r"\||\t|\s{2,}", line) if t.strip()]
    if len(tokens) < 4:
        return None
    norm = " ".join(_normalize_header(t) for t in tokens)
    has_date = "date" in norm
    has_amt = any(w in norm for w in ("amount", "value", "debit"))
    has_units = any(w in norm for w in ("unit", "units", "qty", "quantity"))
    if has_date and has_amt and has_units:
        return tokens
    return None


def _parse_pdf_bytes(raw_bytes: bytes) -> tuple[list[str], list[dict[str, Any]]]:
    if not raw_bytes.startswith(b"%PDF-"):
        raise ValidationError({"file": "File content is not a valid PDF document."})

    try:
        reader = PdfReader(io.BytesIO(raw_bytes))
    except Exception as exc:
        raise ValidationError({"file": f"Invalid PDF file: {exc}"}) from exc

    full_text = "\n".join((page.extract_text() or "") for page in reader.pages).strip()
    if not full_text:
        raise ValidationError(
            {
                "file": (
                    "No extractable text found in PDF. Scanned/image-only PDFs cannot be parsed "
                    "reliably; please upload an Excel (.xlsx) or CSV statement instead."
                )
            }
        )

    lines = [ln.strip() for ln in full_text.splitlines() if ln.strip()]
    date_line_re = re.compile(
        r"^(\d{4}-\d{2}-\d{2}|\d{2}[-/]\d{2}[-/]\d{4}|\d{2}[-\s][A-Za-z]{3}[-\s]\d{4})\b"
    )

    context_scheme = ""
    context_isin = ""
    context_folio = ""
    context_amc = ""
    active_pdf_headers: list[str] | None = None
    parsed_rows: list[dict[str, Any]] = []

    default_headers = [
        "AMC Name",
        "Scheme Name",
        "ISIN",
        "Folio Number",
        "Transaction Date",
        "Transaction Type",
        "Investment Amount",
        "Units Allotted",
        "NAV",
        "Reference Number",
    ]

    for ln in lines:
        amc_m = re.search(r"(?:AMC|Fund\s*House)\s*[:\-]\s*(.+)", ln, re.IGNORECASE)
        if amc_m:
            context_amc = amc_m.group(1).strip()
        scheme_m = re.search(r"(?:Scheme(?:\s*Name)?)\s*[:\-]\s*(.+)", ln, re.IGNORECASE)
        if scheme_m:
            context_scheme = scheme_m.group(1).strip()
        isin_m = re.search(r"\b(INF[A-Z0-9]{9})\b", ln, re.IGNORECASE)
        if isin_m:
            context_isin = isin_m.group(1).upper()
        folio_m = re.search(r"Folio\s*(?:No\.?|Number)?\s*[:\-]\s*([A-Z0-9/\-]+)", ln, re.IGNORECASE)
        if folio_m:
            context_folio = folio_m.group(1).strip()

        detected_hdr = _detect_pdf_header_columns(ln)
        if detected_hdr is not None:
            active_pdf_headers = detected_hdr
            continue

        if "|" in ln:
            parts = [p.strip() for p in ln.split("|")]
            if date_line_re.match(parts[0]):
                if active_pdf_headers is not None and len(parts) >= len(active_pdf_headers):
                    row_map = {h: parts[i] for i, h in enumerate(active_pdf_headers)}
                    row_map.setdefault("AMC Name", context_amc)
                    row_map.setdefault("Scheme Name", context_scheme)
                    row_map.setdefault("ISIN", context_isin)
                    row_map.setdefault("Folio Number", context_folio)
                    parsed_rows.append(row_map)
                elif len(parts) in (5, 6):
                    # Structured 5/6-column pipe line: Date | Scheme | Type | Amount | Units | [NAV]
                    parsed_rows.append(
                        {
                            "AMC Name": context_amc,
                            "Scheme Name": parts[1] or context_scheme,
                            "ISIN": context_isin,
                            "Folio Number": context_folio,
                            "Transaction Date": parts[0],
                            "Transaction Type": parts[2],
                            "Investment Amount": parts[3],
                            "Units Allotted": parts[4],
                            "NAV": parts[5] if len(parts) == 6 else "",
                            "Reference Number": "",
                        }
                    )
                else:
                    parsed_rows.append(
                        {
                            "AMC Name": context_amc,
                            "Scheme Name": context_scheme,
                            "ISIN": context_isin,
                            "Folio Number": context_folio,
                            "Transaction Date": parts[0],
                            "Transaction Type": "",
                            "Investment Amount": "",
                            "Units Allotted": "",
                            "NAV": "",
                            "Reference Number": "",
                            "_pdf_parse_error": (
                                "Ambiguous PDF pipe-delimited column count; cannot reliably align fields."
                            ),
                        }
                    )
                if len(parsed_rows) > MAX_STATEMENT_ROWS:
                    raise ValidationError(
                        {"file": f"Statement exceeds the maximum limit of {MAX_STATEMENT_ROWS} rows."}
                    )
                continue

        if date_line_re.match(ln):
            tokens = [t.strip() for t in re.split(r"\s{2,}|\t", ln) if t.strip()]
            if active_pdf_headers is not None and len(tokens) == len(active_pdf_headers):
                row_map = {h: tokens[i] for i, h in enumerate(active_pdf_headers)}
                row_map.setdefault("AMC Name", context_amc)
                row_map.setdefault("Scheme Name", context_scheme)
                row_map.setdefault("ISIN", context_isin)
                row_map.setdefault("Folio Number", context_folio)
                parsed_rows.append(row_map)
            else:
                # Reject ambiguous unaligned multi-column PDF rows instead of guessing nums[0..2]
                parsed_rows.append(
                    {
                        "AMC Name": context_amc,
                        "Scheme Name": context_scheme,
                        "ISIN": context_isin,
                        "Folio Number": context_folio,
                        "Transaction Date": tokens[0] if tokens else "",
                        "Transaction Type": "",
                        "Investment Amount": "",
                        "Units Allotted": "",
                        "NAV": "",
                        "Reference Number": "",
                        "_pdf_parse_error": (
                            "Ambiguous PDF column alignment: row does not match a detected table "
                            "header. Use Excel (.xlsx) or CSV for complex PDFs."
                        ),
                    }
                )
            if len(parsed_rows) > MAX_STATEMENT_ROWS:
                raise ValidationError(
                    {"file": f"Statement exceeds the maximum limit of {MAX_STATEMENT_ROWS} rows."}
                )

    if not parsed_rows:
        raise ValidationError(
            {
                "file": (
                    "Could not extract structured transaction rows from this PDF. "
                    "Please upload an Excel (.xlsx) or CSV statement."
                )
            }
        )

    headers = list(default_headers)
    if active_pdf_headers:
        for h in active_pdf_headers:
            if h not in headers:
                headers.append(h)
    return headers, parsed_rows


def _match_scheme(
    *,
    scheme_code: str,
    isin: str,
    scheme_name: str,
) -> tuple[MutualFundScheme | None, str | None]:
    if scheme_code:
        found = (
            MutualFundScheme.objects.select_related("asset")
            .filter(scheme_code__iexact=scheme_code.strip())
            .first()
        )
        if found:
            return found, None
    if isin:
        found = (
            MutualFundScheme.objects.select_related("asset")
            .filter(asset__isin__iexact=isin.strip())
            .first()
        )
        if found:
            return found, None
    if scheme_name:
        clean = scheme_name.strip()
        exact = (
            MutualFundScheme.objects.select_related("asset")
            .filter(asset__name__iexact=clean)
        )
        if exact.count() == 1:
            return exact.first(), None
        partial = MutualFundScheme.objects.select_related("asset").filter(
            asset__name__icontains=clean
        )
        count = partial.count()
        if count == 1:
            return partial.first(), None
        if count > 1:
            return None, f"Ambiguous scheme name '{clean}': {count} matching schemes found."
    return None, "Could not match scheme by scheme code, ISIN, or scheme name."


def _detect_existing_duplicate(
    *,
    scheme: MutualFundScheme,
    tx_date: date,
    tx_type: str,
    units: Decimal,
    effective_nav: Decimal,
    reference_number: str,
) -> str | None:
    qs = Transaction.objects.filter(asset=scheme.asset, is_deleted=False)
    if reference_number:
        if qs.filter(external_reference=reference_number).exists():
            return f"Duplicate reference number '{reference_number}' already in ledger."
        ref_pattern = rf"(?:^|\|\s*)Ref:\s*{re.escape(reference_number)}(?:\s*\||$)"
        if qs.filter(notes__regex=ref_pattern).exists():
            return f"Duplicate reference number '{reference_number}' already in ledger."

    candidates = qs.filter(transaction_date=tx_date, transaction_type=tx_type)
    for tx in candidates:
        if abs(tx.quantity - units) <= Decimal("0.000100") and abs(
            tx.unit_price - effective_nav
        ) <= Decimal("0.010000"):
            return (
                f"Matching {tx_type} transaction already exists on {tx_date.isoformat()} "
                f"({tx.quantity} units @ {tx.unit_price})."
            )
    return None


def preview_amc_statement(
    *,
    filename: str,
    raw_bytes: bytes,
    column_mapping: dict[str, str] | None = None,
) -> dict[str, Any]:
    """
    Parse an uploaded AMC statement (CSV, XLSX, or PDF), compute historical NAVs
    from Investment Amount / Units Allotted when NAV is missing, detect discrepancies
    and duplicates, and match against pending SIPInstallment records.
    Does NOT write any transactions to the database.
    """
    if len(raw_bytes) > MAX_STATEMENT_BYTES:
        raise ValidationError(
            {"file": "Uploaded statement exceeds the maximum allowed size of 10 MB."}
        )
    if not raw_bytes:
        raise ValidationError({"file": "Uploaded statement file is empty."})

    lower_name = filename.lower()
    if lower_name.endswith(".csv"):
        file_type = "CSV"
        headers, raw_rows = _parse_csv_bytes(raw_bytes)
    elif lower_name.endswith(".xlsx"):
        file_type = "EXCEL"
        headers, raw_rows = _parse_xlsx_bytes(raw_bytes)
    elif lower_name.endswith(".pdf"):
        file_type = "PDF"
        headers, raw_rows = _parse_pdf_bytes(raw_bytes)
    else:
        raise ValidationError({"file": "Unsupported file format. Upload .xlsx, .csv, or .pdf."})

    if not raw_rows:
        raise ValidationError({"file": "Statement contains no transaction rows."})

    if column_mapping:
        _validate_column_mapping(column_mapping)
    suggested = _suggest_column_mapping(headers)
    effective_mapping = {**suggested, **(column_mapping or {})}
    _validate_column_mapping(effective_mapping)
    file_hash = hashlib.sha256(raw_bytes).hexdigest()

    preview_rows: list[dict[str, Any]] = []
    seen_in_file: set[tuple[str, str, str, str, str]] = set()
    seen_refs_in_file: set[str] = set()
    matched_installment_ids: set[str] = set()
    matched_scheme_assets: set[str] = set()

    for idx, raw in enumerate(raw_rows, start=1):
        def _get(field: str) -> str:
            col = effective_mapping.get(field, "")
            val = raw.get(col, "") if col else ""
            return "" if val is None else str(val).strip()

        def _get_raw(field: str) -> Any:
            col = effective_mapping.get(field, "")
            return raw.get(col) if col else None

        pdf_parse_err = raw.get("_pdf_parse_error")
        amc_name = _get("amc_name")
        scheme_name = _get("scheme_name")
        scheme_code = _get("scheme_code")
        isin = _get("isin").upper()
        folio_number = _get("folio_number")
        ref_no = _get("reference_number")

        tx_date = _parse_date(_get_raw("transaction_date"))
        tx_type_norm = _normalize_tx_type(_get("transaction_type"))
        amount = _parse_decimal(_get_raw("investment_amount"))
        units = _parse_decimal(_get_raw("units_allotted"))
        statement_nav = _parse_decimal(_get_raw("nav"))
        bank_debit = _parse_decimal(_get_raw("bank_debit_amount"))

        errors: list[str] = []
        discrepancy_warning: str | None = None

        if pdf_parse_err:
            errors.append(str(pdf_parse_err))
        else:
            if tx_date is None:
                errors.append("Invalid or missing transaction date.")
            if tx_type_norm is None:
                errors.append("Unsupported transaction type.")
            if amount is None or amount <= Decimal("0"):
                errors.append("Investment amount must be greater than zero.")
            if units is None or units <= Decimal("0"):
                errors.append("Units allotted must be greater than zero.")
            if statement_nav is not None and statement_nav <= Decimal("0"):
                errors.append("Statement NAV must be greater than zero when provided.")

        scheme, scheme_err = _match_scheme(
            scheme_code=scheme_code, isin=isin, scheme_name=scheme_name
        )
        if scheme is None:
            errors.append(scheme_err or "Could not match scheme.")
        else:
            matched_scheme_assets.add(str(scheme.asset_id))

        calculated_nav: Decimal | None = None
        effective_nav: Decimal | None = None
        nav_source = "MISSING"

        if (
            not pdf_parse_err
            and amount is not None
            and amount > Decimal("0")
            and units is not None
            and units > Decimal("0")
        ):
            calculated_nav = (amount / units).quantize(
                Decimal("0.000001"), rounding=ROUND_HALF_UP
            )
            if statement_nav is not None and statement_nav > Decimal("0"):
                effective_nav = statement_nav.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)
                nav_source = "STATEMENT_NAV"
                rel_diff = abs(effective_nav - calculated_nav) / effective_nav
                if rel_diff > DISCREPANCY_TOLERANCE:
                    discrepancy_warning = (
                        f"Statement NAV ({effective_nav}) differs from calculated NAV "
                        f"({calculated_nav}); check stamp duty or charges."
                    )
            else:
                effective_nav = calculated_nav
                nav_source = "CALCULATED_FROM_UNITS"

        if bank_debit is not None and amount is not None and bank_debit != amount:
            debit_msg = (
                f"Bank debit ({bank_debit}) differs from allotment amount ({amount}); "
                "using allotment amount for NAV calculation."
            )
            discrepancy_warning = (
                f"{discrepancy_warning} {debit_msg}".strip() if discrepancy_warning else debit_msg
            )

        match_status = "INVALID" if errors else "UNMATCHED_NEW_TX"
        duplicate_reason: str | None = None
        matched_installment_id: str | None = None
        matched_sip_plan_id: str | None = None

        if not errors and scheme is not None and tx_date is not None and effective_nav is not None:
            file_key = (
                str(scheme.id),
                tx_date.isoformat(),
                tx_type_norm or "BUY",
                str(amount),
                str(units),
            )
            if (ref_no and ref_no in seen_refs_in_file) or file_key in seen_in_file:
                match_status = "DUPLICATE"
                duplicate_reason = "Duplicate row within the uploaded statement."
            else:
                seen_in_file.add(file_key)
                if ref_no:
                    seen_refs_in_file.add(ref_no)

                dup_db = _detect_existing_duplicate(
                    scheme=scheme,
                    tx_date=tx_date,
                    tx_type=tx_type_norm or "BUY",
                    units=units,
                    effective_nav=effective_nav,
                    reference_number=ref_no,
                )
                if dup_db:
                    match_status = "DUPLICATE"
                    duplicate_reason = dup_db
                elif tx_type_norm == "BUY":
                    # Only treat an EXECUTED SIPInstallment as duplicate if date, amount, and units match
                    executed_candidates = SIPInstallment.objects.filter(
                        sip_plan__asset=scheme.asset,
                        status=SIPInstallment.Status.EXECUTED,
                        execution_date=tx_date,
                    )
                    executed_match = None
                    for ex_inst in executed_candidates:
                        amt_ok = (
                            ex_inst.actual_amount is not None
                            and abs(ex_inst.actual_amount - amount) <= Decimal("1.00")
                        )
                        units_ok = (
                            ex_inst.units_allotted is not None
                            and abs(ex_inst.units_allotted - units) <= Decimal("0.010000")
                        )
                        if amt_ok and units_ok:
                            executed_match = ex_inst
                            break

                    if executed_match is not None:
                        match_status = "DUPLICATE"
                        duplicate_reason = (
                            f"SIP installment for {executed_match.due_date.isoformat()} is already EXECUTED."
                        )
                    else:
                        sched_candidates = list(
                            SIPInstallment.objects.select_related("sip_plan")
                            .filter(
                                sip_plan__asset=scheme.asset,
                                status=SIPInstallment.Status.SCHEDULED,
                            )
                            .order_by("due_date")
                        )
                        matching_cands = [
                            cand
                            for cand in sched_candidates
                            if str(cand.id) not in matched_installment_ids
                            and abs((cand.due_date - tx_date).days) <= 7
                            and abs(cand.expected_amount - amount) <= Decimal("1.00")
                        ]
                        if len(matching_cands) == 1:
                            cand = matching_cands[0]
                            match_status = "MATCHED_SIP_INSTALLMENT"
                            matched_installment_id = str(cand.id)
                            matched_sip_plan_id = str(cand.sip_plan_id)
                            matched_installment_ids.add(str(cand.id))
                        elif len(matching_cands) > 1:
                            ambig_msg = (
                                f"Ambiguous SIP match: {len(matching_cands)} scheduled installments "
                                "on this scheme match date and amount; review manually."
                            )
                            discrepancy_warning = (
                                f"{discrepancy_warning} {ambig_msg}".strip()
                                if discrepancy_warning
                                else ambig_msg
                            )

        preview_rows.append(
            {
                "row_number": idx,
                "amc_name": amc_name or (scheme.fund_house if scheme else ""),
                "scheme_id": str(scheme.id) if scheme else None,
                "scheme_name": scheme.asset.name if scheme else scheme_name,
                "scheme_code": scheme.scheme_code if scheme else scheme_code,
                "isin": (scheme.asset.isin if scheme else None) or isin,
                "folio_number": folio_number,
                "transaction_date": tx_date.isoformat() if tx_date else None,
                "transaction_type": tx_type_norm,
                "investment_amount": str(amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
                if amount is not None
                else None,
                "units_allotted": str(units.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP))
                if units is not None
                else None,
                "statement_nav": str(statement_nav.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP))
                if statement_nav is not None
                else None,
                "calculated_nav": str(calculated_nav) if calculated_nav is not None else None,
                "effective_nav": str(effective_nav) if effective_nav is not None else None,
                "nav_source": nav_source,
                "reference_number": ref_no,
                "match_status": match_status,
                "matched_installment_id": matched_installment_id,
                "matched_sip_plan_id": matched_sip_plan_id,
                "duplicate_reason": duplicate_reason,
                "discrepancy_warning": discrepancy_warning,
                "errors": errors,
                "recommended_action": (
                    "IMPORT"
                    if match_status in ("MATCHED_SIP_INSTALLMENT", "UNMATCHED_NEW_TX")
                    and not discrepancy_warning
                    else "SKIP"
                ),
            }
        )

    today = timezone.localdate()
    missing_historical_installments: list[dict[str, Any]] = []
    if matched_scheme_assets:
        missing_qs = (
            SIPInstallment.objects.select_related("sip_plan__asset")
            .filter(
                sip_plan__asset_id__in=list(matched_scheme_assets),
                status=SIPInstallment.Status.SCHEDULED,
                due_date__lte=today,
            )
            .order_by("due_date")
        )
        for inst in missing_qs:
            if str(inst.id) not in matched_installment_ids:
                missing_historical_installments.append(
                    {
                        "installment_id": str(inst.id),
                        "sip_plan_id": str(inst.sip_plan_id),
                        "scheme_name": inst.sip_plan.asset.name,
                        "due_date": inst.due_date.isoformat(),
                        "expected_amount": str(inst.expected_amount),
                    }
                )

    return {
        "filename": filename,
        "file_type": file_type,
        "file_hash": file_hash,
        "headers": headers,
        "suggested_mapping": effective_mapping,
        "canonical_fields": CANONICAL_FIELDS,
        "summary": {
            "total_rows": len(preview_rows),
            "matched_sip_count": sum(
                1 for r in preview_rows if r["match_status"] == "MATCHED_SIP_INSTALLMENT"
            ),
            "unmatched_new_count": sum(
                1 for r in preview_rows if r["match_status"] == "UNMATCHED_NEW_TX"
            ),
            "duplicate_count": sum(1 for r in preview_rows if r["match_status"] == "DUPLICATE"),
            "invalid_count": sum(1 for r in preview_rows if r["match_status"] == "INVALID"),
            "discrepancy_count": sum(1 for r in preview_rows if r["discrepancy_warning"]),
            "missing_historical_sip_count": len(missing_historical_installments),
        },
        "rows": preview_rows,
        "missing_historical_installments": missing_historical_installments,
    }


def _store_statement_market_price(
    *,
    scheme: MutualFundScheme,
    price_date: date,
    nav: Decimal,
    nav_source: str,
) -> None:
    """
    Persist historical NAV in MarketPrice without overwriting MANUAL or MFAPI records.
    Provenance priority: MANUAL > MFAPI > STATEMENT_NAV > CALCULATED_FROM_UNITS.
    """
    if nav <= Decimal("0"):
        return
    if nav_source == "CALCULATED_FROM_UNITS":
        MarketPrice.objects.get_or_create(
            asset=scheme.asset,
            price_date=price_date,
            data_source="CALCULATED_FROM_UNITS",
            defaults={
                "price": nav,
                "currency": scheme.asset.currency,
                "data_type": MarketPrice.DataType.HISTORICAL,
                "data_status": MarketPrice.DataStatus.VALID,
            },
        )
    elif nav_source == "STATEMENT_NAV":
        MarketPrice.objects.get_or_create(
            asset=scheme.asset,
            price_date=price_date,
            data_source="STATEMENT_NAV",
            defaults={
                "price": nav,
                "currency": scheme.asset.currency,
                "data_type": MarketPrice.DataType.HISTORICAL,
                "data_status": MarketPrice.DataStatus.VALID,
            },
        )


@db_transaction.atomic
def confirm_amc_statement_import(
    *,
    filename: str,
    file_type: str,
    file_hash: str,
    items: list[dict[str, Any]],
) -> dict[str, Any]:
    """
    Atomically confirm and import user-approved AMC statement rows.
    - Re-checks duplicate and executed-SIP protection inside the transaction.
    - Creates BUY/SELL transactions via the existing ledger and SIP services.
    - Stores MarketPrice provenance (STATEMENT_NAV / CALCULATED_FROM_UNITS) without overwriting MFAPI/MANUAL.
    """
    if not items:
        raise ValidationError({"items": "No statement rows supplied for confirmation."})

    batch = ImportBatch.objects.create(
        filename=filename[:255] or "amc_statement",
        import_type=file_type if file_type in ("CSV", "EXCEL", "PDF") else ImportBatch.ImportType.CSV,
        file_hash=file_hash[:64],
        status=ImportBatch.Status.PROCESSING,
        total_rows=len(items),
    )

    imported_count = 0
    matched_sip_executed_count = 0
    skipped_count = 0
    duplicate_skipped_count = 0

    for item in items:
        action = str(item.get("action") or "SKIP").strip().upper()
        if action != "IMPORT":
            skipped_count += 1
            continue

        scheme_id = item.get("scheme_id")
        scheme = MutualFundScheme.objects.select_related("asset").filter(pk=scheme_id).first()
        if scheme is None:
            raise ValidationError({"scheme_id": f"Mutual fund scheme '{scheme_id}' not found."})

        tx_date = _parse_date(item.get("transaction_date"))
        tx_type = str(item.get("transaction_type") or "BUY").strip().upper()
        amount = _parse_decimal(item.get("investment_amount"))
        units = _parse_decimal(item.get("units_allotted"))
        effective_nav = _parse_decimal(item.get("effective_nav"))
        nav_source = str(item.get("nav_source") or "CALCULATED_FROM_UNITS").strip()
        folio_number = str(item.get("folio_number") or "").strip()
        ref_no = str(item.get("reference_number") or "").strip()
        matched_inst_id = item.get("matched_installment_id")

        if tx_date is None:
            raise ValidationError({"transaction_date": "Valid transaction date is required."})
        if tx_type not in (Transaction.TransactionType.BUY, Transaction.TransactionType.SELL):
            raise ValidationError({"transaction_type": f"Invalid transaction type '{tx_type}'."})
        if amount is None or amount <= Decimal("0"):
            raise ValidationError({"investment_amount": "Investment amount must be greater than zero."})
        if units is None or units <= Decimal("0"):
            raise ValidationError({"units_allotted": "Units allotted must be greater than zero."})
        if effective_nav is None or effective_nav <= Decimal("0"):
            effective_nav = (amount / units).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)
            nav_source = "CALCULATED_FROM_UNITS"

        note_parts = ["AMC Statement Import"]
        if folio_number:
            note_parts.append(f"Folio: {folio_number}")
        if ref_no:
            note_parts.append(f"Ref: {ref_no}")
        notes = " | ".join(note_parts)

        # Duplicate / existing SIP protection
        dup_reason = _detect_existing_duplicate(
            scheme=scheme,
            tx_date=tx_date,
            tx_type=tx_type,
            units=units,
            effective_nav=effective_nav,
            reference_number=ref_no,
        )
        if dup_reason:
            duplicate_skipped_count += 1
            continue

        if matched_inst_id and tx_type == Transaction.TransactionType.BUY:
            inst = SIPInstallment.objects.select_for_update().filter(
                pk=matched_inst_id, sip_plan__asset=scheme.asset
            ).first()
            if inst is None:
                raise ValidationError(
                    {"matched_installment_id": f"SIP installment '{matched_inst_id}' not found."}
                )
            if inst.status != SIPInstallment.Status.SCHEDULED or inst.transaction_id is not None:
                duplicate_skipped_count += 1
                continue
            execute_installment(
                inst,
                execution_date=tx_date,
                actual_amount=amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
                nav=effective_nav,
                units_allotted=units.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP),
                notes=notes,
                external_reference=ref_no,
            )
            matched_sip_executed_count += 1
            imported_count += 1
        else:
            create_transaction(
                {
                    "asset": scheme.asset,
                    "transaction_type": tx_type,
                    "transaction_date": tx_date,
                    "quantity": units.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP),
                    "unit_price": effective_nav.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP),
                    "brokerage": Decimal("0.0000"),
                    "taxes": Decimal("0.0000"),
                    "other_charges": Decimal("0.0000"),
                    "currency": scheme.asset.currency,
                    "exchange_rate_to_inr": Decimal("1.000000"),
                    "notes": notes,
                    "external_reference": ref_no,
                    "source": Transaction.Source.IMPORT,
                    "import_batch": batch,
                }
            )
            imported_count += 1

        if tx_type == Transaction.TransactionType.BUY:
            _store_statement_market_price(
                scheme=scheme,
                price_date=tx_date,
                nav=effective_nav,
                nav_source=nav_source,
            )

    batch.successful_rows = imported_count
    batch.duplicate_rows = duplicate_skipped_count
    batch.status = ImportBatch.Status.COMPLETED
    batch.save(update_fields=["successful_rows", "duplicate_rows", "status"])

    return {
        "batch_id": str(batch.id),
        "imported_count": imported_count,
        "matched_sip_executed_count": matched_sip_executed_count,
        "skipped_count": skipped_count,
        "duplicate_skipped_count": duplicate_skipped_count,
    }
