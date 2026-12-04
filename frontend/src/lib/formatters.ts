import type { Currency } from "@/types/transaction";

export function formatCurrency(
  value: string | number,
  currency: Currency | string,
  localeOverride?: "en-IN" | "en-US"
): string {
  const num = typeof value === "number" ? value : Number(value);
  if (Number.isNaN(num)) return `${currency} ${value}`;

  const locale = localeOverride ?? (currency === "INR" ? "en-IN" : "en-US");
  return new Intl.NumberFormat(locale, {
    style: "currency",
    currency: currency === "USD" ? "USD" : "INR",
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(num);
}

export function formatPnL(
  value: string | number | null,
  currency: Currency | string,
  localeOverride?: "en-IN" | "en-US"
): string {
  if (value === null) return "Unavailable";
  const num = typeof value === "number" ? value : Number(value);
  if (Number.isNaN(num)) return "—";
  const formatted = formatCurrency(Math.abs(num), currency, localeOverride);
  if (num > 0) return `+${formatted}`;
  if (num < 0) return `-${formatted}`;
  return formatted;
}

export function formatPercentage(value: string | number | null): string {
  if (value === null) return "—";
  const num = typeof value === "number" ? value : Number(value);
  if (Number.isNaN(num)) return "—";
  const sign = num > 0 ? "+" : "";
  return `${sign}${num.toFixed(2)}%`;
}

export function formatQuantity(value: string | number): string {
  const num = typeof value === "number" ? value : Number(value);
  if (Number.isNaN(num)) return String(value);
  return new Intl.NumberFormat("en-IN", {
    minimumFractionDigits: 0,
    maximumFractionDigits: 6,
  }).format(num);
}

export function formatDate(isoDate: string | null): string {
  if (!isoDate) return "—";
  const parsed = new Date(isoDate);
  if (Number.isNaN(parsed.getTime())) return isoDate;
  return parsed.toLocaleDateString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });
}
