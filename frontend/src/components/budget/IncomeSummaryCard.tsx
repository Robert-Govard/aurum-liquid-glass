import { useState } from "react";
import { Check, Pencil, X } from "lucide-react";
import { Card, CardContent } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { useUpdateAppSettings } from "@/hooks/useSettings";
import { formatCurrency, getIntlLocale } from "@/lib/format";
import { useTranslation } from "@/lib/i18n";

interface IncomeSummaryCardProps {
  /** Monthly income from the settings; null = not set yet. */
  income: string | null;
  /** Sum of every budget's monthly limit. */
  plannedTotal: string;
  /** Sum of the fixed budgets, taken off the income first. */
  fixedTotal: string;
  /** What the percent budgets share: income minus the fixed ones. */
  percentBase: string | null;
}

/** The income line above the budgets: how much comes in a month, how much
 * of it the budgets take, and what is left (or missing). The income is
 * edited right here; the server then re-derives every percent budget. */
export function IncomeSummaryCard({ income, plannedTotal, fixedTotal, percentBase }: IncomeSummaryCardProps) {
  const { t, language } = useTranslation();
  const updateSettings = useUpdateAppSettings();
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState("");
  const [error, setError] = useState<string | null>(null);

  function startEditing() {
    setDraft(income ? String(Number(income)) : "");
    setError(null);
    setEditing(true);
  }

  async function save(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      await updateSettings.mutateAsync({ monthly_income: draft ? draft : null });
      setEditing(false);
    } catch {
      setError(t("budget.income.saveError"));
    }
  }

  if (editing) {
    return (
      <Card>
        <CardContent className="pt-4 sm:pt-5">
          <form onSubmit={save} className="flex flex-wrap items-center gap-2">
            <label htmlFor="monthly-income" className="w-full text-sm font-medium text-text-primary sm:w-auto">
              {t("budget.income.inputLabel")}
            </label>
            <Input
              id="monthly-income"
              type="number"
              step="0.01"
              min="0.01"
              inputMode="decimal"
              autoFocus
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              className="min-w-0 flex-1 sm:max-w-48"
            />
            <Button type="submit" disabled={updateSettings.isPending} aria-label={t("common.save")}>
              <Check size={16} />
            </Button>
            <Button type="button" variant="ghost" onClick={() => setEditing(false)} aria-label={t("common.cancel")}>
              <X size={16} />
            </Button>
          </form>
          {error && <p className="mt-2 text-sm text-danger">{error}</p>}
        </CardContent>
      </Card>
    );
  }

  if (!income) {
    return (
      <Card>
        <CardContent className="flex flex-col items-start gap-3 pt-4 sm:flex-row sm:items-center sm:justify-between sm:pt-5">
          <p className="text-sm text-text-muted">{t("budget.income.emptyHint")}</p>
          <Button onClick={startEditing} className="shrink-0">
            {t("budget.income.set")}
          </Button>
        </CardContent>
      </Card>
    );
  }

  const incomeValue = Number(income);
  const planned = Number(plannedTotal);
  const share = incomeValue > 0 ? (planned / incomeValue) * 100 : 0;
  const left = incomeValue - planned;
  const percentLabel = share.toLocaleString(getIntlLocale(language), { maximumFractionDigits: 1 });

  return (
    <Card>
      <CardContent className="space-y-2 pt-4 sm:pt-5">
        <div className="flex items-center gap-2">
          <span className="min-w-0 flex-1 text-sm text-text-muted">{t("budget.income.title")}</span>
          <span className="text-lg font-semibold tabular-nums text-text-primary">{formatCurrency(incomeValue)}</span>
          <button
            type="button"
            aria-label={t("budget.income.edit")}
            onClick={startEditing}
            className="rounded-md p-1.5 text-text-muted hover:bg-surface-2 hover:text-text-primary"
          >
            <Pencil size={15} />
          </button>
        </div>
        <span className="flex h-1.5 overflow-hidden rounded-full bg-surface-2">
          <span
            className="block h-full rounded-full"
            style={{
              width: `${Math.min(100, share)}%`,
              backgroundColor: left < 0 ? "var(--danger)" : "var(--success)",
            }}
          />
        </span>
        <div className="flex flex-col gap-0.5 text-xs sm:flex-row sm:justify-between">
          <span className="text-text-muted">
            {t("budget.income.distributed", { percent: percentLabel, amount: formatCurrency(planned) })}
          </span>
          <span
            className="font-medium tabular-nums"
            style={{ color: left < 0 ? "var(--danger)" : "var(--text-muted)" }}
          >
            {left > 0
              ? t("budget.income.free", { amount: formatCurrency(left) })
              : left < 0
                ? t("budget.income.short", { amount: formatCurrency(-left) })
                : t("budget.income.exact")}
          </span>
        </div>
        {Number(fixedTotal) > 0 && (
          <p className="text-xs text-text-muted">
            {t("budget.income.split", {
              fixed: formatCurrency(Number(fixedTotal)),
              base: formatCurrency(Number(percentBase ?? 0)),
            })}
          </p>
        )}
      </CardContent>
    </Card>
  );
}
