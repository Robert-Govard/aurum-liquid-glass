import { useEffect, useState } from "react";
import { Dialog } from "@/components/ui/Dialog";
import { Button } from "@/components/ui/Button";
import { Input, Label } from "@/components/ui/Input";
import { Select } from "@/components/ui/Select";
import { Switch } from "@/components/ui/Switch";
import { useAccounts } from "@/hooks/useAccounts";
import { useCategories } from "@/hooks/useCategories";
import { useCreateBudget, useUpdateBudget } from "@/hooks/useBudgets";
import { useAppSettings } from "@/hooks/useSettings";
import { formatCurrency } from "@/lib/format";
import { useTranslation } from "@/lib/i18n";
import { translateCategoryName } from "@/lib/categoryLabels";
import type { Budget } from "@/types";

interface BudgetFormModalProps {
  open: boolean;
  onClose: () => void;
  budget?: Budget | null;
  /** Expense categories that already have a budget — excluded from the
   * create picker since each category can only carry one budget. */
  excludeCategoryIds: number[];
  /** What percent budgets share (income minus fixed budgets); null = no
   * income. Used for the "= N ₽" hint. */
  percentBase: string | null;
  /** A running savings plan sets this budget's share: the amount fields are
   * replaced by a note, and only the account can change. */
  managed?: boolean;
}

export function BudgetFormModal({
  open,
  onClose,
  budget,
  excludeCategoryIds,
  percentBase,
  managed = false,
}: BudgetFormModalProps) {
  const { t, language } = useTranslation();
  const { data: categories } = useCategories();
  const { data: accounts } = useAccounts();
  // With an income set, a budget is entered as a share of it and the server
  // derives the limit; without one it stays a plain amount, as before.
  const { data: settings } = useAppSettings();
  const income = settings?.monthly_income ? Number(settings.monthly_income) : null;
  const createBudget = useCreateBudget();
  const updateBudget = useUpdateBudget();

  const [categoryId, setCategoryId] = useState("");
  const [monthlyLimit, setMonthlyLimit] = useState("");
  const [percent, setPercent] = useState("");
  // Editing: the amount is sent only once the user changes it, so saving
  // just a new account never re-derives (and so never shifts) the limit.
  const [amountTouched, setAmountTouched] = useState(false);
  // With an income set: a fixed amount (a constant payment, e.g. a gym
  // subscription) instead of a share — it doesn't follow the income.
  const [fixed, setFixed] = useState(false);
  // "" = no envelope account: the bar shows spending only.
  const [accountId, setAccountId] = useState("");
  const [error, setError] = useState<string | null>(null);

  const availableCategories = (categories ?? [])
    .filter((category) => category.kind === "expense" && !excludeCategoryIds.includes(category.id))
    .sort((a, b) => translateCategoryName(a.name).localeCompare(translateCategoryName(b.name), language));

  useEffect(() => {
    if (!open) return;
    if (budget) {
      setCategoryId(String(budget.category_id));
      setMonthlyLimit(budget.monthly_limit);
      // A fixed budget opened while an income is set starts from the share
      // its current amount already is; it is only a starting point — the
      // amount is sent only if the user edits it (see amountTouched).
      setPercent(
        budget.percent != null
          ? String(Number(budget.percent))
          : income
            ? // Its share of what the percents would share once it is one of them.
              String(
                Number(
                  (
                    (Number(budget.monthly_limit) / (Number(percentBase ?? income) + Number(budget.monthly_limit))) *
                    100
                  ).toFixed(2),
                ),
              )
            : "",
      );
      setAccountId(budget.account_id != null ? String(budget.account_id) : "");
      setFixed(budget.percent == null);
    } else {
      setCategoryId(availableCategories[0] ? String(availableCategories[0].id) : "");
      setMonthlyLimit("");
      setPercent("");
      setAccountId("");
      setFixed(false);
    }
    setAmountTouched(false);
    setError(null);
    // availableCategories is derived from `categories`, not a stable dep — only re-run on open/budget change.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, budget, income, percentBase]);

  const isSaving = createBudget.isPending || updateBudget.isPending;
  // A fixed budget switched to a percent stops counting as fixed, so its
  // own amount joins the base the percents share.
  const hintBase =
    Number(percentBase ?? income ?? 0) + (budget && budget.percent == null ? Number(budget.monthly_limit) : 0);
  // The amount field is validated (and sent) for a new budget, or once edited.
  const amountActive = !budget || amountTouched;

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);

    const linkedAccount = accountId ? Number(accountId) : null;
    const asPercent = income && !fixed;
    const amount = !amountActive ? {} : asPercent ? { percent } : { monthly_limit: monthlyLimit };
    try {
      if (budget) {
        await updateBudget.mutateAsync({
          id: budget.id,
          input: { ...amount, account_id: linkedAccount },
        });
      } else {
        await createBudget.mutateAsync({
          category_id: Number(categoryId),
          ...amount,
          account_id: linkedAccount,
        });
      }
      onClose();
    } catch {
      setError(t("budget.form.saveError"));
    }
  }

  return (
    <Dialog open={open} onClose={onClose} title={budget ? t("budget.form.editTitle") : t("budget.form.newTitle")}>
      <form onSubmit={handleSubmit} className="space-y-3">
        <div>
          <Label htmlFor="budget-category">{t("budget.form.categoryLabel")}</Label>
          {budget ? (
            <p className="text-sm text-text-primary">{translateCategoryName(budget.category_name)}</p>
          ) : availableCategories.length === 0 ? (
            <p className="text-sm text-text-muted">{t("budget.form.noCategoriesAvailable")}</p>
          ) : (
            <Select id="budget-category" required value={categoryId} onChange={(event) => setCategoryId(event.target.value)}>
              {availableCategories.map((category) => (
                <option key={category.id} value={category.id}>
                  {translateCategoryName(category.name)}
                </option>
              ))}
            </Select>
          )}
        </div>

        {managed && budget ? (
          <p className="rounded-lg bg-surface-2 px-3 py-2 text-sm text-text-secondary">
            {t("budget.form.managed", { percent: Number(budget.percent ?? 0) })}
          </p>
        ) : income && (
          <label className="flex items-center gap-2 text-sm text-text-secondary">
            <Switch
              checked={fixed}
              onChange={(checked) => {
                setFixed(checked);
                // Switching the mode is a change of the amount: it is sent.
                setAmountTouched(true);
              }}
              aria-label={t("budget.form.fixedLabel")}
            />
            {t("budget.form.fixedLabel")}
          </label>
        )}

        {managed && budget ? null : income && !fixed ? (
          <div>
            <Label htmlFor="budget-percent">{t("budget.form.percentLabel")}</Label>
            <div className="relative">
              <Input
                id="budget-percent"
                type="number"
                step="0.01"
                min={amountActive ? "0.01" : undefined}
                max={amountActive ? "100" : undefined}
                inputMode="decimal"
                required={amountActive}
                value={percent}
                onChange={(event) => {
                  setPercent(event.target.value);
                  setAmountTouched(true);
                }}
                className="pr-8"
              />
              <span className="pointer-events-none absolute inset-y-0 right-3 flex items-center text-sm text-text-muted">
                %
              </span>
            </div>
            <p className="mt-1 text-xs text-text-muted">
              {t("budget.form.percentHint", {
                amount: formatCurrency(Math.round(hintBase * (Number(percent) || 0)) / 100),
                base: formatCurrency(hintBase),
              })}
            </p>
          </div>
        ) : (
          <div>
            <Label htmlFor="budget-limit">{t("budget.form.limitLabel")}</Label>
            <Input
              id="budget-limit"
              type="number"
              step="0.01"
              min={amountActive ? "0.01" : undefined}
              required={amountActive}
              value={monthlyLimit}
              onChange={(event) => {
                setMonthlyLimit(event.target.value);
                setAmountTouched(true);
              }}
            />
          </div>
        )}

        <div>
          <Label htmlFor="budget-account">{t("budget.form.accountLabel")}</Label>
          <Select id="budget-account" value={accountId} onChange={(event) => setAccountId(event.target.value)}>
            <option value="">{t("budget.form.noAccount")}</option>
            {(accounts ?? []).map((account) => (
              <option key={account.id} value={account.id}>
                {account.name}
              </option>
            ))}
          </Select>
          <p className="mt-1 text-xs text-text-muted">{t("budget.form.accountHint")}</p>
        </div>

        {error && <p className="text-sm text-danger">{error}</p>}

        <div className="flex justify-end gap-2 pt-2">
          <Button type="button" variant="ghost" onClick={onClose}>
            {t("common.cancel")}
          </Button>
          <Button type="submit" disabled={isSaving || (!budget && availableCategories.length === 0)}>
            {isSaving ? t("common.saving") : t("common.save")}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
