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
  isRemainder: boolean;
  account_archived: boolean;
}

interface AllocationLinesProps {
  kind: AllocationKind;
  lines: AllocationLineView[];
  values: Record<number, string>;
  onChange: (accountId: number, value: string) => void;
}

export function AllocationLines({ kind, lines, values, onChange }: AllocationLinesProps) {
  const { t } = useTranslation();

  return (
    <ul className="divide-y divide-gridline">
      {lines.map((line, index) => {
        const value = values[line.account_id] ?? "0";
        const planned = Number(line.planned ?? 0);
        const already = Number(line.already ?? 0);
        const after = already + (Number(value) || 0);
        const showPlan = kind === "plan_fill" && line.planned !== null;
        const fillBefore = planned > 0 ? Math.min(100, Math.max(0, (already / planned) * 100)) : 0;
        const fillAfter = planned > 0 ? Math.min(100, Math.max(0, (after / planned) * 100)) : 0;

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
                <span className="shrink-0 text-xs tabular-nums text-text-muted">
                  {line.account_archived
                    ? t("allocation.archived")
                    : line.isRemainder
                    ? t("allocation.remainderLine")
                    : showPlan
                      ? `${formatCurrency(already)} / ${formatCurrency(planned)}`
                      : `${Number(line.percent ?? 0)}%`}
                </span>
              </div>
              {showPlan && (
                <span className="relative mt-2 ml-7 block h-1.5 overflow-hidden rounded-full bg-surface-2">
                  {/* Light segment = what this allocation adds on top of what's already there. */}
                  <span
                    className="absolute inset-y-0 left-0 rounded-full opacity-40"
                    style={{ width: `${fillAfter}%`, backgroundColor: "var(--success)" }}
                  />
                  <span
                    className="absolute inset-y-0 left-0 rounded-full"
                    style={{ width: `${fillBefore}%`, backgroundColor: "var(--success)" }}
                  />
                </span>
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
