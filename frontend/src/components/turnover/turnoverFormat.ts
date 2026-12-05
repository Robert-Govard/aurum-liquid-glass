import { formatCurrencyExact, getIntlLocale } from "@/lib/format";
import type { PurchaseStatus } from "@/types";

/** Money in «Оборот» is shown to the kopeck — it is reconciled against the bank. */
export const fmtMoney = (value: string | number | null | undefined) => formatCurrencyExact(Number(value ?? 0));

export const PURCHASE_STATUSES: PurchaseStatus[] = [
  "ordered",
  "paid",
  "in_transit",
  "received",
  "checking",
  "in_stock",
  "listed",
  "sold",
  "lost",
  "returned",
];

/** Groups used by the Purchases filter and by status colors. */
export type PurchaseGroup = "transit" | "stock" | "sold" | "writeoff" | "ordered";

export function purchaseGroup(status: PurchaseStatus): PurchaseGroup {
  if (status === "paid" || status === "in_transit") return "transit";
  if (status === "received" || status === "checking" || status === "in_stock" || status === "listed") return "stock";
  if (status === "sold") return "sold";
  if (status === "lost" || status === "returned") return "writeoff";
  return "ordered";
}

/** Empty input → null; otherwise the text as-is (the API parses decimals). */
export const toNullable = (value: string) => (value.trim() === "" ? null : value.trim());

export function todayIso(): string {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

/** "2026-11-01" → «нояб. 2026 г.» in the interface language. */
export function fmtMonth(isoMonth: string): string {
  return new Intl.DateTimeFormat(getIntlLocale(), { month: "short", year: "numeric" }).format(new Date(`${isoMonth}T00:00:00`));
}

/** Fraction from the API ("0.2533") → «25,3 %»; null → «—». */
export function fmtPercent(fraction: string | null | undefined): string {
  if (fraction === null || fraction === undefined) return "—";
  return `${(Number(fraction) * 100).toLocaleString(getIntlLocale(), { maximumFractionDigits: 1 })} %`;
}
