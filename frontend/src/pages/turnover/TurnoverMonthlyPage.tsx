import { Bar, BarChart, Cell, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { TurnoverLayout } from "@/components/turnover/TurnoverLayout";
import { fmtMoney, fmtMonth } from "@/components/turnover/turnoverFormat";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { useTurnoverMonthly } from "@/hooks/useTurnover";
import { formatCurrency } from "@/lib/format";
import { useTranslation, type TranslationKey } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import type { TurnoverMonthRow } from "@/types";

/** Columns of the monthly report, in the order of the Excel sheet. Money
 * columns are formatted to the kopeck, counts as plain numbers. */
const COLUMNS: { key: keyof TurnoverMonthRow; label: TranslationKey; money: boolean; signed?: boolean }[] = [
  { key: "bought_count", label: "turnover.monthly.boughtCount", money: false },
  { key: "bought_sum", label: "turnover.monthly.boughtSum", money: true },
  { key: "delivery_sum", label: "turnover.purchase.delivery", money: true },
  { key: "received_count", label: "turnover.monthly.receivedCount", money: false },
  { key: "sold_count", label: "turnover.product.sold", money: false },
  { key: "revenue", label: "turnover.revenue", money: true },
  { key: "cogs", label: "turnover.monthly.cogs", money: true },
  { key: "sale_costs", label: "turnover.monthly.saleCosts", money: true },
  { key: "write_offs", label: "turnover.monthly.writeOffs", money: true },
  { key: "net_profit", label: "turnover.overview.netProfit", money: true, signed: true },
  { key: "capital_end", label: "turnover.monthly.capitalEnd", money: true },
];

function cell(row: TurnoverMonthRow, key: keyof TurnoverMonthRow, money: boolean): string {
  return money ? fmtMoney(row[key]) : String(row[key]);
}

function signedTone(value: string): string {
  const n = Number(value);
  return n < 0 ? "text-danger" : n > 0 ? "text-success" : "text-text-primary";
}

export function TurnoverMonthlyPage() {
  const { t } = useTranslation();
  const { data: rows, isLoading } = useTurnoverMonthly();
  const list = rows ?? [];
  const chartData = list.map((r) => ({ month: r.month, capital: Number(r.capital_end), profit: Number(r.net_profit) }));

  return (
    <TurnoverLayout>
      {isLoading ? (
        <p className="py-10 text-center text-sm text-text-muted">{t("common.loading")}</p>
      ) : list.length === 0 ? (
        <Card className="p-6">
          <p className="text-center text-sm text-text-muted">{t("turnover.monthly.empty")}</p>
        </Card>
      ) : (
        <>
          <div className="grid gap-4 lg:grid-cols-2">
            <ChartCard title={t("turnover.monthly.capitalChart")}>
              <LineChart data={chartData} margin={{ top: 8, right: 8, bottom: 0, left: 8 }}>
                <XAxis dataKey="month" tickFormatter={fmtMonth} axisLine={false} tickLine={false} tick={{ fill: "var(--text-muted)", fontSize: 11 }} />
                <YAxis hide domain={["auto", "auto"]} />
                <Tooltip content={<MonthTooltip valueKey="capital" label={t("turnover.monthly.capitalEnd")} />} />
                <Line type="monotone" dataKey="capital" stroke="var(--series-1)" strokeWidth={2} dot={{ r: 3 }} isAnimationActive={false} />
              </LineChart>
            </ChartCard>
            <ChartCard title={t("turnover.monthly.profitChart")}>
              <BarChart data={chartData} margin={{ top: 8, right: 8, bottom: 0, left: 8 }}>
                <XAxis dataKey="month" tickFormatter={fmtMonth} axisLine={false} tickLine={false} tick={{ fill: "var(--text-muted)", fontSize: 11 }} />
                <YAxis hide />
                <Tooltip
                  content={<MonthTooltip valueKey="profit" label={t("turnover.overview.netProfit")} />}
                  cursor={{ fill: "var(--surface-2)" }}
                />
                <Bar dataKey="profit" radius={[2, 2, 0, 0]} isAnimationActive={false}>
                  {chartData.map((point) => (
                    <Cell key={point.month} fill={point.profit < 0 ? "var(--danger)" : "var(--success)"} />
                  ))}
                </Bar>
              </BarChart>
            </ChartCard>
          </div>

          {/* Desktop: the full table, like the Excel sheet. */}
          <Card className="hidden md:block">
            <CardContent className="overflow-x-auto pt-4 sm:pt-5">
              <table className="w-full whitespace-nowrap text-sm">
                <thead>
                  <tr className="text-xs text-text-muted">
                    <th className="pb-2 pr-3 text-left font-normal">{t("turnover.monthly.month")}</th>
                    {COLUMNS.map((c) => (
                      <th key={c.key} className="pb-2 pl-3 text-right font-normal">
                        {t(c.label)}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-gridline">
                  {list.map((row) => (
                    <tr key={row.month}>
                      <td className="py-2 pr-3 text-text-primary">{fmtMonth(row.month)}</td>
                      {COLUMNS.map((c) => (
                        <td
                          key={c.key}
                          className={cn(
                            "py-2 pl-3 text-right tabular-nums",
                            c.signed ? signedTone(String(row[c.key])) : "text-text-secondary"
                          )}
                        >
                          {cell(row, c.key, c.money)}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>

          {/* Phones: one card per month, newest first. */}
          <div className="space-y-3 md:hidden">
            {[...list].reverse().map((row) => (
              <Card key={row.month} className="p-4">
                <div className="flex items-baseline justify-between gap-3">
                  <p className="text-sm font-semibold text-text-primary">{fmtMonth(row.month)}</p>
                  <p className={cn("text-sm font-semibold tabular-nums", signedTone(row.net_profit))}>{fmtMoney(row.net_profit)}</p>
                </div>
                <dl className="mt-2 grid grid-cols-2 gap-x-3 gap-y-1.5 text-xs">
                  {COLUMNS.filter((c) => c.key !== "net_profit").map((c) => (
                    <div key={c.key} className="flex justify-between gap-2">
                      <dt className="truncate text-text-muted">{t(c.label)}</dt>
                      <dd className="shrink-0 tabular-nums text-text-primary">{cell(row, c.key, c.money)}</dd>
                    </div>
                  ))}
                </dl>
              </Card>
            ))}
          </div>
        </>
      )}
    </TurnoverLayout>
  );
}

function ChartCard({ title, children }: { title: string; children: React.ReactElement }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
      </CardHeader>
      <CardContent>
        <div className="h-52 w-full sm:h-60">
          <ResponsiveContainer width="100%" height="100%">
            {children}
          </ResponsiveContainer>
        </div>
      </CardContent>
    </Card>
  );
}

function MonthTooltip({
  active,
  payload,
  valueKey,
  label,
}: {
  active?: boolean;
  payload?: Array<{ payload: { month: string; capital: number; profit: number } }>;
  valueKey: "capital" | "profit";
  label: string;
}) {
  if (!active || !payload?.length) return null;
  const point = payload[0].payload;
  return (
    <div className="rounded-lg border border-border bg-surface-1 px-3 py-2 text-sm shadow-md">
      <p className="text-text-muted">{fmtMonth(point.month)}</p>
      <p className="font-medium text-text-primary">
        {label}: {formatCurrency(point[valueKey])}
      </p>
    </div>
  );
}
