import { Input } from "@/components/ui/Input";
import { formatCurrency } from "@/lib/format";
import { useTranslation } from "@/lib/i18n";
import type { AllocationKind } from "@/types";

/** One envelope row on the allocation page — a preview line, or a share of
 * the leftover whose account isn't one of the profile's rules. */
export interface AllocationLineView {
  account_id: number;
  account_name: string;
  goal_id: number | null;
  planned: string | null;
  /** Rule percent (percent profiles) or, on a remainder row, its share of the leftover. */
  percent: string | null;
  already: string | null;
  /** Budget-linked envelopes: spent in the budget's category this month. */
  spent?: string | null;
  /** Budget-linked envelopes: what is on the account. */
  balance?: string | null;
  /** What counts toward the plan (falls back to `already`). */
  covered?: string | null;
  /** The part of the suggestion that is this account's share of the leftover. */
  surplus?: string | null;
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

const EPSILON = 0.005;

function pct(part: number, scale: number): number {
  return scale > 0 ? Math.min(100, Math.max(0, (part / scale) * 100)) : 0;
}

export function AllocationLines({ kind, lines, total, values, onChange }: AllocationLinesProps) {
  const { t } = useTranslation();

  return (
    <ul className="divide-y divide-gridline">
      {lines.map((line, index) => {
        const value = values[line.account_id] ?? "0";
        const added = Math.max(0, Number(value) || 0);
        const planned = Number(line.planned ?? 0);
        // What already counts toward the plan: spent + on the account for a
        // budget envelope (the budget page's bar), this month's transfers otherwise.
        const covered = Number(line.covered ?? line.already ?? 0);
        const hasBudget = line.spent != null && line.balance != null;
        const spent = Number(line.spent ?? 0);
        const balance = Number(line.balance ?? 0);
        const after = covered + added;
        const showPlan = kind === "plan_fill" && line.planned !== null && !line.isRemainder;
        const missing = Math.max(0, planned - covered);
        // Typed beyond the plan: fine as long as it is the line's share of the
        // leftover; past that it is flagged.
        const towardPlan = Math.min(added, missing);
        const extra = added - towardPlan;
        const surplus = Number(line.surplus ?? 0);
        const overPlan = showPlan && extra > surplus + EPSILON;
        const actualPercent = total > 0 ? Math.round((added / total) * 1000) / 10 : 0;

        // Bar segments. Plan lines measure against the plan (or against what
        // they reach, when that's more, so the parts keep their proportions):
        // grey = spent, green = on the account (or moved this month), blue =
        // this allocation. Percent and remainder lines measure against the
        // amount being allocated — either way the bar follows what is typed.
        let segments: Array<{ width: number; color: string }>;
        if (showPlan) {
          const scale = Math.max(planned, after);
          segments = hasBudget
            ? [
                { width: pct(spent, scale), color: "var(--text-muted)" },
                { width: pct(Math.max(0, balance), scale), color: "var(--success)" },
                { width: pct(added, scale), color: "var(--series-1)" },
              ]
            : [
                { width: pct(covered, scale), color: "var(--success)" },
                { width: pct(added, scale), color: "var(--series-1)" },
              ];
        } else {
          segments = [{ width: pct(added, total), color: "var(--series-1)" }];
        }

        let caption: string;
        if (line.account_archived) caption = t("allocation.archived");
        else if (showPlan)
          caption = `${formatCurrency(after)} / ${formatCurrency(planned)}${
            line.planned_from_budget ? ` · ${t("allocation.fromBudgetShort")}` : ""
          }`;
        else if (line.isRemainder)
          caption = t("allocation.surplusShare", { percent: Number(line.percent ?? 0), actual: actualPercent });
        else caption = t("allocation.percentCaption", { actual: actualPercent, planned: Number(line.percent ?? 0) });

        // The note under a plan line: what is already there, then what this
        // allocation does to the plan.
        const notes: string[] = [];
        if (showPlan && !line.account_archived) {
          if (hasBudget) {
            notes.push(t("allocation.spentNote", { amount: formatCurrency(spent) }));
            notes.push(t("allocation.balanceNote", { amount: formatCurrency(balance) }));
          } else if (covered !== 0) {
            notes.push(t("allocation.movedNote", { amount: formatCurrency(covered) }));
          }
          if (missing <= EPSILON) notes.push(t("allocation.planDone"));
          else if (added <= EPSILON) notes.push(t("allocation.missingNote", { amount: formatCurrency(missing) }));
          else if (towardPlan < missing - EPSILON)
            notes.push(
              t("allocation.addedOfNeed", {
                added: formatCurrency(towardPlan),
                left: formatCurrency(missing - towardPlan),
              })
            );
          else notes.push(t("allocation.addedToPlan", { added: formatCurrency(towardPlan) }));
          if (extra > EPSILON && !overPlan) notes.push(t("allocation.surplusNote", { amount: formatCurrency(extra) }));
        }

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
                  {segments.map((segment, segmentIndex) => (
                    <span
                      key={segmentIndex}
                      className="h-full transition-[width] duration-200"
                      style={{ width: `${segment.width}%`, backgroundColor: segment.color }}
                    />
                  ))}
                </span>
              )}
              {notes.length > 0 && (
                <p className="mt-1 ml-7 text-xs tabular-nums text-text-muted">{notes.join(" · ")}</p>
              )}
              {overPlan && (
                <p className="mt-1 ml-7 text-xs tabular-nums text-danger">
                  {t("allocation.overPlan", { amount: formatCurrency(extra - surplus) })}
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
