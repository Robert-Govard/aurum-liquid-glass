import { Input } from "@/components/ui/Input";
import { formatCurrency } from "@/lib/format";
import { useTranslation } from "@/lib/i18n";
import type { AllocationKind } from "@/types";

/** One envelope row on the allocation page — a preview line, or the
 * remainder account when it isn't one of the profile's rules. */
export interface AllocationLineView {
  account_id: number;
  account_name: string;
  goal_id: number | null;
  planned: string | null;
  percent: string | null;
  already: string | null;
  /** Fixed-budget envelopes: paid in the budget's category this month. */
  paid?: string | null;
  /** What counts toward the plan (falls back to `already`). */
  covered?: string | null;
  isRemainder: boolean;
  account_archived: boolean;
  /** The plan comes from the account's budget. */
  planned_from_budget?: boolean;
}

interface AllocationLinesProps {
  kind: AllocationKind;
  lines: AllocationLineView[];
  /** The amount being allocated — scale for percent and remainder lines. */
  total: number;
  values: Record<number, string>;
  onChange: (accountId: number, value: string) => void;
}

export function AllocationLines({ kind, lines, total, values, onChange }: AllocationLinesProps) {
  const { t } = useTranslation();

  return (
    <ul className="divide-y divide-gridline">
      {lines.map((line, index) => {
        const value = values[line.account_id] ?? "0";
        const added = Math.max(0, Number(value) || 0);
        const planned = Number(line.planned ?? 0);
        // The bar starts from what already counts toward the plan: transfers,
        // or a bill already paid this month for a fixed budget.
        const already = Number(line.covered ?? line.already ?? 0);
        const paid = Number(line.paid ?? 0);
        const after = already + added;
        const showPlan = kind === "plan_fill" && line.planned !== null;
        // Plan lines measure against the monthly plan; percent and remainder
        // lines against the amount being allocated — either way the bar
        // follows whatever is typed into this line's field right now.
        const scale = showPlan ? planned : total;
        const clamp = (part: number) => (scale > 0 ? Math.min(100, Math.max(0, (part / scale) * 100)) : 0);
        const baseFill = showPlan ? clamp(already) : 0;
        const addedFill = Math.max(0, clamp(showPlan ? after : added) - baseFill);
        const overPlan = showPlan && after > planned;
        const actualPercent = total > 0 ? Math.round((added / total) * 1000) / 10 : 0;

        let caption: string;
        if (line.account_archived) caption = t("allocation.archived");
        else if (showPlan)
          caption = `${formatCurrency(after)} / ${formatCurrency(planned)}${
            line.planned_from_budget ? ` · ${t("allocation.fromBudgetShort")}` : ""
          }`;
        else if (line.isRemainder) caption = `${t("allocation.remainderLine")} · ${actualPercent}%`;
        else caption = t("allocation.percentCaption", { actual: actualPercent, planned: Number(line.percent ?? 0) });

        return (
          <li key={line.account_id} className="flex flex-col gap-2 py-3 sm:flex-row sm:items-center sm:gap-4">
            <div className="min-w-0 flex-1">
              <div className="flex items-baseline gap-2">
                <span className="w-5 shrink-0 text-xs tabular-nums text-text-muted">
                  {line.isRemainder ? "+" : index + 1}
                </span>
                <span className="min-w-0 flex-1 truncate text-sm font-medium text-text-primary">
                  {line.account_name}
                </span>
                <span
                  className="shrink-0 text-xs tabular-nums"
                  style={{ color: overPlan ? "var(--danger)" : "var(--text-muted)" }}
                >
                  {caption}
                </span>
              </div>
              {!line.account_archived && (
                <span className="mt-2 ml-7 flex h-1.5 overflow-hidden rounded-full bg-surface-2">
                  {/* Solid green = already moved this month; bright segment = this allocation. */}
                  <span
                    className="h-full transition-[width] duration-200"
                    style={{ width: `${baseFill}%`, backgroundColor: "var(--success)" }}
                  />
                  <span
                    className="h-full transition-[width] duration-200"
                    style={{ width: `${addedFill}%`, backgroundColor: "var(--series-1)" }}
                  />
                </span>
              )}
              {showPlan && paid > 0 && added === 0 && !line.account_archived && (
                <p className="mt-1 ml-7 text-xs tabular-nums text-text-muted">
                  {paid >= planned
                    ? t("allocation.paidCovered", { amount: formatCurrency(paid) })
                    : t("allocation.paidPart", {
                        amount: formatCurrency(paid),
                        left: formatCurrency(Math.max(0, planned - already)),
                      })}
                </p>
              )}
              {showPlan && added > 0 && !line.account_archived && (
                <p className="mt-1 ml-7 text-xs tabular-nums text-text-muted">
                  {overPlan
                    ? t("allocation.overPlan", { amount: formatCurrency(after - planned) })
                    : t("allocation.addedOfNeed", {
                        added: formatCurrency(added),
                        left: formatCurrency(Math.max(0, planned - after)),
                      })}
                </p>
              )}
            </div>
            <div className="pl-7 sm:w-36 sm:pl-0">
              <Input
                type="number"
                inputMode="decimal"
                min="0"
                step="0.01"
                aria-label={t("allocation.amountFor", { name: line.account_name })}
                className="text-right tabular-nums"
                value={value}
                disabled={line.account_archived}
                onChange={(event) => onChange(line.account_id, event.target.value)}
              />
            </div>
          </li>
        );
      })}
    </ul>
  );
}
