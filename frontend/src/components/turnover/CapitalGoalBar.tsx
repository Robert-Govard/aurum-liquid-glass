import { Card } from "@/components/ui/Card";
import { fmtMoney } from "@/components/turnover/turnoverFormat";
import { useTranslation } from "@/lib/i18n";

interface Props {
  capital: string;
  goal: string;
  /** Fraction of the goal reached, as the API returns it ("0.0512"). */
  progress: string;
}

/** Progress of the business capital towards its goal — the headline of
 * «Оборот». The bar is clamped to 0…100 %, the caption shows the real
 * percentage even past the goal. */
export function CapitalGoalBar({ capital, goal, progress }: Props) {
  const { t } = useTranslation();
  const percent = Number(progress) * 100;
  const width = Math.min(100, Math.max(0, percent));
  const left = Math.max(0, Number(goal) - Number(capital));

  return (
    <Card className="p-4 sm:p-5">
      <div>
        <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
          <p className="text-xs font-semibold uppercase tracking-wide text-text-muted">{t("turnover.overview.goal")}</p>
          <p className="text-sm tabular-nums text-text-muted">
            {fmtMoney(capital)} / {fmtMoney(goal)}
          </p>
        </div>
        <div
          className="mt-3 h-2.5 w-full overflow-hidden rounded-full bg-surface-2"
          role="progressbar"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={Math.round(width)}
        >
          <div className="h-full rounded-full bg-success transition-[width]" style={{ width: `${width}%` }} />
        </div>
        <p className="mt-2 text-xs text-text-muted">
          {t("turnover.overview.goalCaption", { percent: percent.toFixed(1), left: fmtMoney(left) })}
        </p>
      </div>
    </Card>
  );
}
