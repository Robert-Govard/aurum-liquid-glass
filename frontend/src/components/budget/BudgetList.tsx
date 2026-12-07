import { Pencil, Trash2 } from "lucide-react";
import { getCategoryIcon } from "@/lib/icons";
import { formatCurrency, getIntlLocale } from "@/lib/format";
import { useTranslation } from "@/lib/i18n";
import { translateCategoryName } from "@/lib/categoryLabels";
import type { BudgetStatus } from "@/types";

/** One coloured piece of the bar; width is in % of the whole bar. */
interface BarSegment {
  width: number;
  color: string;
}

interface BudgetBar {
  /** Amount shown before "/ limit". */
  value: number;
  /** Raw percent of the limit (can exceed 100 or be negative). */
  percent: number;
  segments: BarSegment[];
  note: string;
  noteColor: string;
}

const clampWidth = (value: number) => Math.max(0, Math.min(100, value));

type Translate = ReturnType<typeof useTranslation>["t"];

/** Spending budget: the bar fills as money is spent; red once over. */
function spendingBar(item: BudgetStatus, t: Translate): BudgetBar {
  const spent = Number(item.spent);
  const limit = Number(item.monthly_limit);
  return {
    value: spent,
    percent: item.percent,
    segments: [{ width: clampWidth(item.percent), color: item.is_over_budget ? "var(--danger)" : "var(--success)" }],
    note: item.is_over_budget
      ? t("budget.overBy", { amount: formatCurrency(spent - limit) })
      : t("budget.remaining", { amount: formatCurrency(limit - spent) }),
    noteColor: item.is_over_budget ? "var(--danger)" : "var(--text-muted)",
  };
}

/** Envelope budget: the plan counts as covered by what was already spent in
 * the category this month plus what still sits on the linked account. The
 * bar shows both parts: grey = spent, green = still on the account. Past the
 * plan the parts are scaled to the total so the bar stays full but keeps
 * their proportions. */
function envelopeBar(item: BudgetStatus, balance: number, t: Translate): BudgetBar {
  const limit = Number(item.monthly_limit);
  const spent = Number(item.spent);
  const available = Math.max(0, balance);
  const covered = spent + balance;
  const scale = Math.max(limit, spent + available);
  const status =
    covered < limit
      ? t("budget.envelope.short", { amount: formatCurrency(limit - covered) })
      : covered > limit
        ? t("budget.envelope.extra", { amount: formatCurrency(covered - limit) })
        : t("budget.envelope.full");
  const parts = [
    t("budget.envelope.spent", { amount: formatCurrency(spent) }),
    t("budget.envelope.onAccount", { account: item.account_name ?? "", amount: formatCurrency(balance) }),
    status,
  ];
  return {
    value: covered,
    percent: limit ? (covered / limit) * 100 : 0,
    segments: scale
      ? [
          { width: clampWidth((spent / scale) * 100), color: "var(--text-muted)" },
          { width: clampWidth((available / scale) * 100), color: "var(--success)" },
        ]
      : [],
    note: parts.join(" · "),
    // A negative balance means the account is overdrawn: worth a red note.
    noteColor: balance < 0 ? "var(--danger)" : "var(--text-muted)",
  };
}

interface BudgetListProps {
  items: BudgetStatus[];
  onEdit: (item: BudgetStatus) => void;
  onDelete: (item: BudgetStatus) => void;
}

export function BudgetList({ items, onEdit, onDelete }: BudgetListProps) {
  const { t, language } = useTranslation();

  if (items.length === 0) {
    return <p className="py-10 text-center text-sm text-text-muted">{t("budget.empty")}</p>;
  }

  return (
    <ul className="divide-y divide-gridline">
      {items.map((item) => {
        const Icon = getCategoryIcon(item.category_icon);
        const limit = Number(item.monthly_limit);
        const bar =
          item.account_balance != null ? envelopeBar(item, Number(item.account_balance), t) : spendingBar(item, t);

        return (
          <li key={item.budget_id} className="py-3">
            <div className="flex items-center gap-3">
              <span
                className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full"
                style={{ backgroundColor: `${item.category_color}26` }}
              >
                <Icon size={16} style={{ color: item.category_color }} />
              </span>
              <span className="min-w-0 flex-1 truncate text-sm font-medium text-text-primary">
                {translateCategoryName(item.category_name)}
              </span>
              <span className="shrink-0 text-right text-sm tabular-nums text-text-primary">
                {formatCurrency(bar.value)} <span className="text-text-muted">/ {formatCurrency(limit)}</span>
                {item.percent_of_income != null && (
                  <span className="block text-[11px] leading-tight text-text-muted">
                    {t("budget.ofIncome", { percent: Number(item.percent_of_income).toLocaleString(getIntlLocale(language)) })}
                  </span>
                )}
              </span>
              <span className="flex shrink-0 gap-1">
                <button
                  type="button"
                  aria-label={t("common.edit")}
                  onClick={() => onEdit(item)}
                  className="rounded-md p-1.5 text-text-muted hover:bg-surface-2 hover:text-text-primary"
                >
                  <Pencil size={15} />
                </button>
                <button
                  type="button"
                  aria-label={t("common.delete")}
                  onClick={() => onDelete(item)}
                  className="rounded-md p-1.5 text-text-muted hover:bg-surface-2 hover:text-danger"
                >
                  <Trash2 size={15} />
                </button>
              </span>
            </div>
            <div className="mt-2 flex items-center gap-2 pl-12">
              <span className="flex h-1.5 flex-1 overflow-hidden rounded-full bg-surface-2">
                {bar.segments.map((segment, index) => (
                  <span
                    key={index}
                    className="block h-full first:rounded-l-full last:rounded-r-full"
                    style={{ width: `${segment.width}%`, backgroundColor: segment.color }}
                  />
                ))}
              </span>
              <span className="w-10 shrink-0 text-right text-xs tabular-nums text-text-muted">
                {bar.percent.toFixed(0)}%
              </span>
            </div>
            <p className="mt-1 pl-12 text-xs" style={{ color: bar.noteColor }}>
              {bar.note}
            </p>
          </li>
        );
      })}
    </ul>
  );
}
