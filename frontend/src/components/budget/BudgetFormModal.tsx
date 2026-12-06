import { useEffect, useState } from "react";
import { Dialog } from "@/components/ui/Dialog";
import { Button } from "@/components/ui/Button";
import { Input, Label } from "@/components/ui/Input";
import { Select } from "@/components/ui/Select";
import { useAccounts } from "@/hooks/useAccounts";
import { useCategories } from "@/hooks/useCategories";
import { useCreateBudget, useUpdateBudget } from "@/hooks/useBudgets";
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
}

export function BudgetFormModal({ open, onClose, budget, excludeCategoryIds }: BudgetFormModalProps) {
  const { t, language } = useTranslation();
  const { data: categories } = useCategories();
  const { data: accounts } = useAccounts();
  const createBudget = useCreateBudget();
  const updateBudget = useUpdateBudget();

  const [categoryId, setCategoryId] = useState("");
  const [monthlyLimit, setMonthlyLimit] = useState("");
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
      setAccountId(budget.account_id != null ? String(budget.account_id) : "");
    } else {
      setCategoryId(availableCategories[0] ? String(availableCategories[0].id) : "");
      setMonthlyLimit("");
      setAccountId("");
    }
    setError(null);
    // availableCategories is derived from `categories`, not a stable dep — only re-run on open/budget change.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, budget]);

  const isSaving = createBudget.isPending || updateBudget.isPending;

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);

    const linkedAccount = accountId ? Number(accountId) : null;
    try {
      if (budget) {
        await updateBudget.mutateAsync({
          id: budget.id,
          input: { monthly_limit: monthlyLimit, account_id: linkedAccount },
        });
      } else {
        await createBudget.mutateAsync({
          category_id: Number(categoryId),
          monthly_limit: monthlyLimit,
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

        <div>
          <Label htmlFor="budget-limit">{t("budget.form.limitLabel")}</Label>
          <Input
            id="budget-limit"
            type="number"
            step="0.01"
            min="0.01"
            required
            value={monthlyLimit}
            onChange={(event) => setMonthlyLimit(event.target.value)}
          />
        </div>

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
