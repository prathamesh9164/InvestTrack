from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP


@dataclass(frozen=True)
class CashFlow:
    flow_date: date
    amount: Decimal


@dataclass(frozen=True)
class XIRRResult:
    rate: Decimal | None
    percentage: Decimal | None
    status: str  # "CALCULATED" | "INSUFFICIENT_DATA" | "CONVERGENCE_FAILED"
    reason: str = ""


def _xnpv(rate: Decimal, cash_flows: list[CashFlow], base_date: date) -> Decimal:
    """Calculate Net Present Value using Decimal arithmetic."""
    one_plus_r = Decimal("1") + rate
    if one_plus_r <= Decimal("0"):
        raise ValueError("1 + rate must be positive.")
    total = Decimal("0")
    days_in_year = Decimal("365")
    for cf in cash_flows:
        exponent = Decimal((cf.flow_date - base_date).days) / days_in_year
        total += cf.amount / (one_plus_r ** exponent)
    return total


def _dxnpv(rate: Decimal, cash_flows: list[CashFlow], base_date: date) -> Decimal:
    """Derivative of XNPV with respect to rate."""
    one_plus_r = Decimal("1") + rate
    if one_plus_r <= Decimal("0"):
        raise ValueError("1 + rate must be positive.")
    total = Decimal("0")
    days_in_year = Decimal("365")
    for cf in cash_flows:
        exponent = Decimal((cf.flow_date - base_date).days) / days_in_year
        if exponent == Decimal("0"):
            continue
        total -= exponent * cf.amount / (one_plus_r ** (exponent + Decimal("1")))
    return total


def calculate_xirr(cash_flows: list[CashFlow]) -> XIRRResult:
    """
    Calculate annualized XIRR using Decimal Newton-Raphson with bisection fallback.
    BUY transactions must be negative cash flows; SELL proceeds, dividends, and
    terminal market value must be positive cash flows.
    """
    non_zero = [cf for cf in cash_flows if cf.amount != Decimal("0")]
    if len(non_zero) < 2:
        return XIRRResult(
            rate=None,
            percentage=None,
            status="INSUFFICIENT_DATA",
            reason="At least two non-zero cash flows are required for XIRR.",
        )

    has_positive = any(cf.amount > Decimal("0") for cf in non_zero)
    has_negative = any(cf.amount < Decimal("0") for cf in non_zero)
    if not (has_positive and has_negative):
        return XIRRResult(
            rate=None,
            percentage=None,
            status="INSUFFICIENT_DATA",
            reason="XIRR requires both cash outflows (investments) and inflows (proceeds/value).",
        )

    dates = {cf.flow_date for cf in non_zero}
    if len(dates) < 2:
        return XIRRResult(
            rate=None,
            percentage=None,
            status="INSUFFICIENT_DATA",
            reason="Cash flows must span at least two distinct dates.",
        )

    ordered = sorted(non_zero, key=lambda c: c.flow_date)
    base_date = ordered[0].flow_date
    tolerance = Decimal("1e-7")

    # 1. Newton-Raphson from multiple initial guesses
    for guess in (Decimal("0.10"), Decimal("0.00"), Decimal("-0.20"), Decimal("0.50")):
        rate = guess
        for _ in range(60):
            try:
                f_val = _xnpv(rate, ordered, base_date)
                if abs(f_val) < tolerance:
                    pct = (rate * Decimal("100")).quantize(
                        Decimal("0.01"), rounding=ROUND_HALF_UP
                    )
                    return XIRRResult(rate=rate, percentage=pct, status="CALCULATED")
                df_val = _dxnpv(rate, ordered, base_date)
                if df_val == Decimal("0"):
                    break
                next_rate = rate - (f_val / df_val)
                if next_rate <= Decimal("-0.9999") or next_rate > Decimal("1000"):
                    break
                if abs(next_rate - rate) < tolerance:
                    pct = (next_rate * Decimal("100")).quantize(
                        Decimal("0.01"), rounding=ROUND_HALF_UP
                    )
                    return XIRRResult(rate=next_rate, percentage=pct, status="CALCULATED")
                rate = next_rate
            except (InvalidOperation, ValueError, ZeroDivisionError, OverflowError):
                break

    # 2. Bisection fallback on [-0.99, 10.0]
    low = Decimal("-0.99")
    high = Decimal("10.0")
    try:
        f_low = _xnpv(low, ordered, base_date)
        f_high = _xnpv(high, ordered, base_date)
        if f_low * f_high <= Decimal("0"):
            for _ in range(100):
                mid = (low + high) / Decimal("2")
                f_mid = _xnpv(mid, ordered, base_date)
                if abs(f_mid) < tolerance or (high - low) < tolerance:
                    pct = (mid * Decimal("100")).quantize(
                        Decimal("0.01"), rounding=ROUND_HALF_UP
                    )
                    return XIRRResult(rate=mid, percentage=pct, status="CALCULATED")
                if f_low * f_mid <= Decimal("0"):
                    high = mid
                    f_high = f_mid
                else:
                    low = mid
                    f_low = f_mid
    except (InvalidOperation, ValueError, ZeroDivisionError, OverflowError):
        pass

    return XIRRResult(
        rate=None,
        percentage=None,
        status="CONVERGENCE_FAILED",
        reason="Numerical XIRR solver did not converge for the given cash flows.",
    )
