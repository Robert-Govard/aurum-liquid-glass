import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { AlertTriangle, Settings, Split } from "lucide-react";
import { StatCard } from "@/components/dashboard/StatCard";
import { CapitalGoalBar } from "@/components/turnover/CapitalGoalBar";
import { TurnoverLayout } from "@/components/turnover/TurnoverLayout";
import { TurnoverSettingsModal } from "@/components/turnover/TurnoverSettingsModal";
import { fmtMoney, fmtMonth, fmtPercent } from "@/components/turnover/turnoverFormat";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { useTurnoverOverview, useTurnoverSettings } from "@/hooks/useTurnover";
import { useTranslation, type TranslationKey } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import type { TurnoverMonthRow, TurnoverOverview } from "@/types";

const tone = (value: string) => (Number(value) < 0 ? "danger" : Number(value) > 0 ? "success" : "default");

export function TurnoverOverviewPage() {
  const { t } = useTranslation();
  const { data: overview, isLoading } = useTurnoverOverview();
  const { data: settings } = useTurnoverSettings();
  const [settingsOpen, setSettingsOpen] = useState(false);

  return (
    <TurnoverLayout
      actions={
        <Button variant="secondary" onClick={() => setSettingsOpen(true)}>
          <Settings size={16} />
          <span className="hidden sm:inline">{t("turnover.settings.title")}</span>
        </Button>
      }
    >
      {isLoading || !overview ? (
        <p className="py-10 text-center text-sm text-text-muted">{t("common.loading")}</p>
      ) : (
        <OverviewBody overview={overview} onOpenSettings={() => setSettingsOpen(true)} />
      )}
      <TurnoverSettingsModal open={settingsOpen} onClose={() => setSettingsOpen(false)} settings={settings} />
    </TurnoverLayout>
  );
}

function OverviewBody({ overview: o, onOpenSettings }: { overview: TurnoverOverview; onOpenSettings: () => void }) {
  const { t } = useTranslation();
  return (
    <>
      {o.warnings.length > 0 && (
        <Card className="border-danger/40 p-4">
          <ul className="space-y-1.5 text-sm">
            {o.warnings.map((w) => (
              <li key={w} className="flex items-start gap-2 text-text-secondary">
                <AlertTriangle size={16} className="mt-0.5 shrink-0 text-danger" />
                <span>
                  {t(`turnover.warning.${w}` as TranslationKey)}
                  {w === "no_business_account" && (
                    <button type="button" onClick={onOpenSettings} className="ml-1 font-medium text-text-primary underline">
                      {t("turnover.settings.open")}
                    </button>
                  )}
                </span>
              </li>
            ))}
          </ul>
        </Card>
      )}

      <CapitalGoalBar capital={o.capital} goal={o.capital_goal} progress={o.goal_progress} />

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard label={t("turnover.overview.capital")} value={fmtMoney(o.capital)} caption={t("turnover.overview.capitalCaption")} />
        <StatCard label={t("turnover.overview.money")} value={fmtMoney(o.money)} caption={t("turnover.overview.moneyCaption")} tone={tone(o.money)} />
        <StatCard
          label={t("turnover.product.inTransit")}
          value={fmtMoney(o.in_transit_value)}
          caption={t("turnover.overview.units", { count: o.in_transit })}
        />
        <StatCard
          label={t("turnover.product.inStock")}
          value={fmtMoney(o.in_stock_value)}
          caption={t("turnover.overview.units", { count: o.in_stock })}
        />
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>{t("turnover.overview.result")}</CardTitle>
          </CardHeader>
          <CardContent>
            <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-sm sm:grid-cols-3">
              <Fact label={t("turnover.revenue")} value={fmtMoney(o.revenue)} />
              <Fact label={t("turnover.overview.grossProfit")} value={fmtMoney(o.gross_profit)} tone={tone(o.gross_profit)} />
              <Fact label={t("turnover.overview.netProfit")} value={fmtMoney(o.net_profit)} tone={tone(o.net_profit)} />
              <Fact
                label={t("turnover.overview.avgProfit")}
                value={o.avg_profit_per_unit === null ? "—" : fmtMoney(o.avg_profit_per_unit)}
              />
              <Fact label={t("turnover.overview.margin")} value={fmtPercent(o.margin)} />
              <Fact label={t("turnover.overview.boughtSold")} value={`${o.bought} / ${o.sold}`} />
            </dl>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>{t("turnover.overview.losses")}</CardTitle>
          </CardHeader>
          <CardContent>
            <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-sm">
              <Fact label={t("turnover.overview.lostCount")} value={String(o.lost_count)} />
              <Fact label={t("turnover.overview.lostCost")} value={fmtMoney(o.lost_cost)} />
              <Fact label={t("turnover.overview.compensations")} value={fmtMoney(o.compensations)} />
              <Fact label={t("turnover.overview.netLoss")} value={fmtMoney(o.net_loss)} tone={tone(o.net_loss)} />
            </dl>
          </CardContent>
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <MonthCompare thisMonth={o.this_month} prevMonth={o.prev_month} />
        <ProfitSplit overview={o} onOpenSettings={onOpenSettings} />
      </div>
    </>
  );
}

function Fact({ label, value, tone: factTone = "default" }: { label: string; value: string; tone?: "default" | "success" | "danger" }) {
  return (
    <div className="min-w-0">
      <dt className="truncate text-xs text-text-muted">{label}</dt>
      <dd
        className={cn(
          "truncate font-medium tabular-nums",
          factTone === "danger" ? "text-danger" : factTone === "success" ? "text-success" : "text-text-primary"
        )}
      >
        {value}
      </dd>
    </div>
  );
}

function MonthCompare({ thisMonth, prevMonth }: { thisMonth: TurnoverMonthRow; prevMonth: TurnoverMonthRow }) {
  const { t } = useTranslation();
  const rows: { label: string; pick: (m: TurnoverMonthRow) => string }[] = [
    { label: t("turnover.revenue"), pick: (m) => fmtMoney(m.revenue) },
    { label: t("turnover.overview.netProfit"), pick: (m) => fmtMoney(m.net_profit) },
    { label: t("turnover.product.sold"), pick: (m) => String(m.sold_count) },
    { label: t("turnover.monthly.capitalEnd"), pick: (m) => fmtMoney(m.capital_end) },
  ];
  return (
    <Card>
      <CardHeader>
        <CardTitle>{t("turnover.overview.thisVsPrev")}</CardTitle>
      </CardHeader>
      <CardContent>
        <table className="w-full text-sm">
          <thead>
            <tr className="text-xs text-text-muted">
              <th className="pb-2 text-left font-normal" />
              <th className="pb-2 text-right font-normal">{fmtMonth(thisMonth.month)}</th>
              <th className="pb-2 text-right font-normal">{fmtMonth(prevMonth.month)}</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gridline">
            {rows.map((row) => (
              <tr key={row.label}>
                <td className="py-2 text-text-secondary">{row.label}</td>
                <td className="py-2 text-right font-medium tabular-nums text-text-primary">{row.pick(thisMonth)}</td>
                <td className="py-2 text-right tabular-nums text-text-muted">{row.pick(prevMonth)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </CardContent>
    </Card>
  );
}

/** How this month's net profit splits by the chosen percent profile, with a
 * shortcut into «Распределение» pre-filled with that amount. */
function ProfitSplit({ overview: o, onOpenSettings }: { overview: TurnoverOverview; onOpenSettings: () => void }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { data: settings } = useTurnoverSettings();
  const profit = Number(o.this_month.net_profit);
  const allocateUrl = `/allocate?amount=${encodeURIComponent(o.this_month.net_profit)}${
    settings?.profit_profile_id ? `&profile=${settings.profit_profile_id}` : ""
  }`;
  return (
    <Card>
      <CardHeader>
        <CardTitle>{t("turnover.overview.split")}</CardTitle>
        {o.profit_split.length > 0 && (
          <Button variant="secondary" onClick={() => navigate(allocateUrl)}>
            <Split size={16} />
            {t("turnover.overview.splitGo")}
          </Button>
        )}
      </CardHeader>
      <CardContent>
        {o.profit_split.length > 0 ? (
          <ul className="divide-y divide-gridline text-sm">
            {o.profit_split.map((row) => (
              <li key={row.account_id} className="flex items-center justify-between gap-3 py-2">
                <span className="min-w-0 truncate text-text-secondary">
                  {row.account_name} <span className="text-text-muted">· {Number(row.percent)}%</span>
                </span>
                <span className="shrink-0 font-medium tabular-nums text-text-primary">{fmtMoney(row.amount)}</span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-text-muted">
            {profit <= 0 ? t("turnover.overview.splitNoProfit") : t("turnover.overview.splitNoProfile")}
            {profit > 0 && (
              <button type="button" onClick={onOpenSettings} className="ml-1 font-medium text-text-primary underline">
                {t("turnover.settings.open")}
              </button>
            )}
          </p>
        )}
      </CardContent>
    </Card>
  );
}
