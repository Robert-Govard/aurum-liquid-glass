import { useEffect, useState } from "react";
import { ForecastFields, forecastInput, forecastValuesFrom, type ForecastValues } from "@/components/turnover/ForecastFields";
import { TurnoverLayout } from "@/components/turnover/TurnoverLayout";
import { fmtMoney, fmtMonth } from "@/components/turnover/turnoverFormat";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { useSaveTurnoverSettings, useTurnoverForecast, useTurnoverOverview, useTurnoverSettings } from "@/hooks/useTurnover";
import { useTranslation } from "@/lib/i18n";
import type { TurnoverForecastScenario } from "@/types";

export function TurnoverForecastPage() {
  const { t } = useTranslation();
  const { data: settings } = useTurnoverSettings();
  const { data: scenarios, isLoading } = useTurnoverForecast();
  const { data: overview } = useTurnoverOverview();
  const save = useSaveTurnoverSettings();
  const [values, setValues] = useState<ForecastValues | null>(null);
  const [error, setError] = useState<string | null>(null);

  // The form follows the saved settings whenever they load or change.
  useEffect(() => {
    if (settings) setValues(forecastValuesFrom(settings));
  }, [settings]);

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    if (!values) return;
    setError(null);
    try {
      await save.mutateAsync(forecastInput(values));
    } catch {
      setError(t("turnover.saveError"));
    }
  }

  const dirty = !!settings && !!values && JSON.stringify(values) !== JSON.stringify(forecastValuesFrom(settings));

  return (
    <TurnoverLayout>
      <Card>
        <CardHeader>
          <CardTitle>{t("turnover.forecast.params")}</CardTitle>
        </CardHeader>
        <CardContent>
          {!values ? (
            <p className="text-sm text-text-muted">{t("common.loading")}</p>
          ) : (
            <form onSubmit={handleSubmit} className="space-y-3">
              <ForecastFields idPrefix="fc" values={values} onChange={(key, value) => setValues((prev) => (prev ? { ...prev, [key]: value } : prev))} />
              <p className="text-xs text-text-muted">
                {t("turnover.forecast.hint", {
                  capital: overview ? fmtMoney(overview.capital) : "…",
                  goal: overview ? fmtMoney(overview.capital_goal) : "…",
                })}
              </p>
              {error && <p className="text-sm text-danger">{error}</p>}
              <div className="flex justify-end">
                <Button type="submit" disabled={!dirty || save.isPending}>
                  {save.isPending ? t("common.saving") : t("turnover.forecast.recalc")}
                </Button>
              </div>
            </form>
          )}
        </CardContent>
      </Card>

      {isLoading ? (
        <p className="py-10 text-center text-sm text-text-muted">{t("common.loading")}</p>
      ) : (
        <div className="grid gap-3 md:grid-cols-3">
          {(scenarios ?? []).map((s) => (
            <ScenarioCard key={s.sales_per_month} scenario={s} />
          ))}
        </div>
      )}
    </TurnoverLayout>
  );
}

function ScenarioCard({ scenario: s }: { scenario: TurnoverForecastScenario }) {
  const { t } = useTranslation();
  const reached = s.reach_month !== null;
  return (
    <Card className="p-4 sm:p-5">
      <p className="text-xs font-semibold uppercase tracking-wide text-text-muted">
        {t("turnover.forecast.scenario", { count: s.sales_per_month })}
      </p>
      <p className="mt-1.5 text-2xl font-semibold text-text-primary">
        {reached ? fmtMonth(s.reach_month as string) : t("turnover.forecast.notReached")}
      </p>
      <p className="mt-1 text-xs text-text-muted">
        {reached ? t("turnover.forecast.monthsToGoal", { count: s.months_to_goal ?? 0 }) : t("turnover.forecast.notReachedHint")}
      </p>
      <dl className="mt-3 space-y-1.5 border-t border-gridline pt-3 text-sm">
        {reached && (
          <Row label={t("turnover.forecast.salesToGoal")} value={String(s.sales_to_goal ?? "—")} />
        )}
        {reached && s.profit_to_goal !== null && <Row label={t("turnover.forecast.profitToGoal")} value={fmtMoney(s.profit_to_goal)} />}
        <Row label={t("turnover.forecast.capital12")} value={fmtMoney(s.capital_12m)} />
        <Row label={t("turnover.forecast.sold12")} value={String(s.sold_12m)} />
        <Row
          label={t("turnover.forecast.shortage12")}
          value={String(s.shortage_months_12m)}
          danger={s.shortage_months_12m > 0}
        />
      </dl>
    </Card>
  );
}

function Row({ label, value, danger }: { label: string; value: string; danger?: boolean }) {
  return (
    <div className="flex justify-between gap-3">
      <dt className="text-text-muted">{label}</dt>
      <dd className={danger ? "font-medium tabular-nums text-danger" : "font-medium tabular-nums text-text-primary"}>{value}</dd>
    </div>
  );
}
