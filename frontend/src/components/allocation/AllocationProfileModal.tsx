import { useEffect, useState } from "react";
import { ArrowDown, ArrowUp, Plus, Trash2 } from "lucide-react";
import { Dialog } from "@/components/ui/Dialog";
import { Button } from "@/components/ui/Button";
import { Input, Label } from "@/components/ui/Input";
import { Select } from "@/components/ui/Select";
import { Switch } from "@/components/ui/Switch";
import { useBudgets } from "@/hooks/useBudgets";
import { formatCurrency } from "@/lib/format";
import { useAccounts } from "@/hooks/useAccounts";
import { useGoals } from "@/hooks/useGoals";
import { useDeleteAllocationProfile, useSaveAllocationProfile } from "@/hooks/useAllocation";
import { ApiError } from "@/api/client";
import { useTranslation } from "@/lib/i18n";
import type { AllocationKind, AllocationProfile } from "@/types";

interface AllocationProfileModalProps {
  open: boolean;
  onClose: () => void;
  /** null = create a new profile. */
  profile: AllocationProfile | null;
  onSaved?: (profileId: number) => void;
}

interface RuleRow {
  account_id: string;
  value: string;
  goal_id: string;
  /** plan_fill: the plan is the account's budget; `value` is then only the
   * fallback used while the account has no budget. */
  fromBudget: boolean;
}

/** One account's share of the leftover, in percent. */
interface ShareRow {
  account_id: string;
  percent: string;
}

interface FormState {
  name: string;
  kind: AllocationKind;
  /** Empty = the leftover stays on the source account. */
  shares: ShareRow[];
  rules: RuleRow[];
}

const EMPTY_FORM: FormState = { name: "", kind: "plan_fill", shares: [], rules: [] };

function toForm(profile: AllocationProfile): FormState {
  return {
    name: profile.name,
    kind: profile.kind,
    shares: profile.remainder_shares.map((share) => ({
      account_id: String(share.account_id),
      percent: String(Number(share.percent)),
    })),
    rules: profile.rules.map((rule) => ({
      account_id: String(rule.account_id),
      value:
        (profile.kind === "plan_fill" ? rule.amount : rule.percent) == null
          ? ""
          : String(Number(profile.kind === "plan_fill" ? rule.amount : rule.percent)),
      goal_id: rule.goal_id ? String(rule.goal_id) : "",
      fromBudget: rule.amount_from_budget,
    })),
  };
}

export function AllocationProfileModal({ open, onClose, profile, onSaved }: AllocationProfileModalProps) {
  const { t } = useTranslation();
  // Archived accounts are needed too: a rule saved before its account was
  // archived must still show that account (labelled) so it can be replaced.
  const { data: accounts } = useAccounts(true);
  const { data: goals } = useGoals();
  // account id -> its budget's monthly limit (lowest budget id wins, as on
  // the server), for rules that take their plan from the budget.
  const { data: budgets } = useBudgets();
  const budgetLimitByAccount = new Map<string, string>();
  for (const budget of [...(budgets ?? [])].sort((a, b) => a.id - b.id)) {
    if (budget.account_id != null && !budgetLimitByAccount.has(String(budget.account_id))) {
      budgetLimitByAccount.set(String(budget.account_id), budget.monthly_limit);
    }
  }
  const save = useSaveAllocationProfile();
  const remove = useDeleteAllocationProfile();

  const [form, setForm] = useState<FormState>(EMPTY_FORM);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setForm(profile ? toForm(profile) : EMPTY_FORM);
    setError(null);
  }, [open, profile]);

  const allAccounts = accounts ?? [];
  const activeAccounts = allAccounts.filter((account) => !account.is_archived);
  /** Active accounts plus the currently selected one, even if archived. */
  function optionsWith(selectedId: string) {
    return allAccounts.filter((account) => !account.is_archived || String(account.id) === selectedId);
  }
  function accountLabel(account: { name: string; is_archived: boolean }) {
    return account.is_archived ? `${account.name} (${t("allocation.archived")})` : account.name;
  }
  const usedAccountIds = new Set(form.rules.map((rule) => rule.account_id));
  const percentTotal = form.rules.reduce((sum, rule) => sum + (Number(rule.value) || 0), 0);
  const usedShareIds = new Set(form.shares.map((share) => share.account_id));
  const sharesTotal = Math.round(form.shares.reduce((sum, share) => sum + (Number(share.percent) || 0), 0) * 100) / 100;
  const sharesValid = form.shares.length === 0 || sharesTotal === 100;

  function updateShare(index: number, patch: Partial<ShareRow>) {
    setForm((prev) => ({
      ...prev,
      shares: prev.shares.map((share, i) => (i === index ? { ...share, ...patch } : share)),
    }));
  }

  function addShare() {
    const free = activeAccounts.find((account) => !usedShareIds.has(String(account.id)));
    if (!free) return;
    // The new share starts with whatever is still missing to 100%.
    const rest = Math.max(0, Math.round((100 - sharesTotal) * 100) / 100);
    setForm((prev) => ({ ...prev, shares: [...prev.shares, { account_id: String(free.id), percent: String(rest) }] }));
  }

  function updateRule(index: number, patch: Partial<RuleRow>) {
    setForm((prev) => ({ ...prev, rules: prev.rules.map((rule, i) => (i === index ? { ...rule, ...patch } : rule)) }));
  }

  function moveRule(index: number, delta: -1 | 1) {
    setForm((prev) => {
      const target = index + delta;
      if (target < 0 || target >= prev.rules.length) return prev;
      const rules = [...prev.rules];
      [rules[index], rules[target]] = [rules[target], rules[index]];
      return { ...prev, rules };
    });
  }

  function addRule() {
    const free = activeAccounts.find((account) => !usedAccountIds.has(String(account.id)));
    if (!free) return;
    setForm((prev) => ({ ...prev, rules: [...prev.rules, { account_id: String(free.id), value: "", goal_id: "", fromBudget: false }] }));
  }

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    const isPlan = form.kind === "plan_fill";
    try {
      const saved = await save.mutateAsync({
        id: profile?.id ?? null,
        input: {
          name: form.name.trim(),
          kind: form.kind,
          remainder_account_id: null,
          remainder_shares: form.shares.map((share) => ({
            account_id: Number(share.account_id),
            percent: share.percent,
          })),
          rules: form.rules.map((rule) => {
            const fromBudget = isPlan && rule.fromBudget;
            return {
              account_id: Number(rule.account_id),
              goal_id: rule.goal_id ? Number(rule.goal_id) : null,
              // From the budget the own amount is only a fallback — sent
              // when filled in, so the plan survives the budget going away.
              amount: isPlan && (!fromBudget || rule.value) ? rule.value : null,
              percent: isPlan ? null : rule.value,
              amount_from_budget: fromBudget,
            };
          }),
        },
      });
      onSaved?.(saved.id);
      onClose();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t("allocation.form.saveError"));
    }
  }

  async function handleDelete() {
    if (!profile || !window.confirm(t("allocation.form.confirmDelete", { name: profile.name }))) return;
    await remove.mutateAsync(profile.id);
    onClose();
  }

  return (
    <Dialog
      open={open}
      onClose={onClose}
      title={profile ? t("allocation.form.editTitle") : t("allocation.form.newTitle")}
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <Label htmlFor="allocation-name">{t("allocation.form.nameLabel")}</Label>
            <Input
              id="allocation-name"
              required
              maxLength={100}
              placeholder={t("allocation.form.namePlaceholder")}
              value={form.name}
              onChange={(event) => setForm((prev) => ({ ...prev, name: event.target.value }))}
            />
          </div>
          <div>
            <Label htmlFor="allocation-kind">{t("allocation.form.kindLabel")}</Label>
            <Select
              id="allocation-kind"
              value={form.kind}
              onChange={(event) => setForm((prev) => ({ ...prev, kind: event.target.value as AllocationKind }))}
            >
              <option value="plan_fill">{t("allocation.kind.plan_fill")}</option>
              <option value="percent">{t("allocation.kind.percent")}</option>
            </Select>
          </div>
        </div>
        <p className="text-xs text-text-muted">{t(`allocation.kindHint.${form.kind}`)}</p>

        <div className="space-y-2">
          <Label>{t("allocation.form.rulesLabel")}</Label>
          {form.rules.length === 0 && <p className="text-sm text-text-muted">{t("allocation.form.noRules")}</p>}
          {form.rules.map((rule, index) => (
            <div key={index} className="rounded-xl border border-border p-2.5">
              <div className="flex items-center gap-2">
                <span className="w-5 shrink-0 text-xs tabular-nums text-text-muted">{index + 1}</span>
                <div className="min-w-0 flex-1">
                  <Select
                    aria-label={t("allocation.form.accountLabel")}
                    value={rule.account_id}
                    onChange={(event) => updateRule(index, { account_id: event.target.value })}
                  >
                    {optionsWith(rule.account_id)
                      .filter((account) => account.id === Number(rule.account_id) || !usedAccountIds.has(String(account.id)))
                      .map((account) => (
                        <option key={account.id} value={account.id}>
                          {accountLabel(account)}
                        </option>
                      ))}
                  </Select>
                </div>
                <span className="flex shrink-0">
                  <button
                    type="button"
                    aria-label={t("allocation.form.moveUp")}
                    disabled={index === 0}
                    onClick={() => moveRule(index, -1)}
                    className="rounded-md p-1.5 text-text-muted hover:bg-surface-2 disabled:opacity-30"
                  >
                    <ArrowUp size={15} />
                  </button>
                  <button
                    type="button"
                    aria-label={t("allocation.form.moveDown")}
                    disabled={index === form.rules.length - 1}
                    onClick={() => moveRule(index, 1)}
                    className="rounded-md p-1.5 text-text-muted hover:bg-surface-2 disabled:opacity-30"
                  >
                    <ArrowDown size={15} />
                  </button>
                  <button
                    type="button"
                    aria-label={t("common.delete")}
                    onClick={() => setForm((prev) => ({ ...prev, rules: prev.rules.filter((_, i) => i !== index) }))}
                    className="rounded-md p-1.5 text-text-muted hover:bg-surface-2 hover:text-danger"
                  >
                    <Trash2 size={15} />
                  </button>
                </span>
              </div>
              <div className="mt-2 grid grid-cols-1 gap-2 pl-7 sm:grid-cols-2">
                {form.kind === "plan_fill" && rule.fromBudget && budgetLimitByAccount.has(rule.account_id) ? (
                  <Input
                    readOnly
                    aria-label={t("allocation.form.planLabel")}
                    value={formatCurrency(budgetLimitByAccount.get(rule.account_id)!)}
                    className="text-text-muted"
                  />
                ) : (
                  <Input
                    type="number"
                    inputMode="decimal"
                    required
                    min="0.01"
                    step="0.01"
                    max={form.kind === "percent" ? "100" : undefined}
                    aria-label={form.kind === "plan_fill" ? t("allocation.form.planLabel") : t("allocation.form.percentLabel")}
                    placeholder={
                      // From the budget, but the account has none: the own
                      // amount is required so the plan is never silently 0.
                      form.kind === "plan_fill"
                        ? rule.fromBudget
                          ? t("allocation.form.noBudget")
                          : t("allocation.form.planLabel")
                        : t("allocation.form.percentLabel")
                    }
                    value={rule.value}
                    onChange={(event) => updateRule(index, { value: event.target.value })}
                  />
                )}
                <Select
                  aria-label={t("allocation.form.goalLabel")}
                  value={rule.goal_id}
                  onChange={(event) => updateRule(index, { goal_id: event.target.value })}
                >
                  <option value="">{t("allocation.form.noGoal")}</option>
                  {(goals ?? []).map((goal) => (
                    <option key={goal.id} value={goal.id}>
                      {t("allocation.form.goalOption", { name: goal.name })}
                    </option>
                  ))}
                </Select>
              </div>
              {form.kind === "plan_fill" && (budgetLimitByAccount.has(rule.account_id) || rule.fromBudget) && (
                <label className="mt-2 flex items-center gap-2 pl-7 text-xs text-text-muted">
                  <Switch
                    checked={rule.fromBudget}
                    onChange={(checked) => updateRule(index, { fromBudget: checked })}
                    aria-label={t("allocation.form.fromBudget")}
                  />
                  {t("allocation.form.fromBudget")}
                </label>
              )}
            </div>
          ))}
          <Button
            type="button"
            variant="secondary"
            className="w-full"
            disabled={activeAccounts.length === usedAccountIds.size}
            onClick={addRule}
          >
            <Plus size={16} />
            {t("allocation.form.addRule")}
          </Button>
          {form.kind === "percent" && (
            <p className={percentTotal > 100 ? "text-xs text-danger" : "text-xs text-text-muted"}>
              {t("allocation.form.percentTotal", { total: Number(percentTotal.toFixed(2)) })}
            </p>
          )}
        </div>

        <div className="space-y-2">
          <Label>{t("allocation.form.remainderLabel")}</Label>
          <p className="text-xs text-text-muted">{t("allocation.form.remainderHint")}</p>
          {form.shares.length === 0 && <p className="text-sm text-text-muted">{t("allocation.form.noRemainder")}</p>}
          {form.shares.map((share, index) => (
            <div key={index} className="flex items-center gap-2">
              <div className="min-w-0 flex-1">
                <Select
                  aria-label={t("allocation.form.accountLabel")}
                  value={share.account_id}
                  onChange={(event) => updateShare(index, { account_id: event.target.value })}
                >
                  {optionsWith(share.account_id)
                    .filter((account) => account.id === Number(share.account_id) || !usedShareIds.has(String(account.id)))
                    .map((account) => (
                      <option key={account.id} value={account.id}>
                        {accountLabel(account)}
                      </option>
                    ))}
                </Select>
              </div>
              <div className="relative w-24 shrink-0">
                <Input
                  type="number"
                  inputMode="decimal"
                  required
                  min="0.01"
                  max="100"
                  step="0.01"
                  aria-label={t("allocation.form.percentLabel")}
                  className="pr-7 text-right tabular-nums"
                  value={share.percent}
                  onChange={(event) => updateShare(index, { percent: event.target.value })}
                />
                <span className="pointer-events-none absolute top-1/2 right-2.5 -translate-y-1/2 text-xs text-text-muted">
                  %
                </span>
              </div>
              <button
                type="button"
                aria-label={t("common.delete")}
                onClick={() => setForm((prev) => ({ ...prev, shares: prev.shares.filter((_, i) => i !== index) }))}
                className="shrink-0 rounded-md p-1.5 text-text-muted hover:bg-surface-2 hover:text-danger"
              >
                <Trash2 size={15} />
              </button>
            </div>
          ))}
          <Button
            type="button"
            variant="secondary"
            className="w-full"
            disabled={activeAccounts.length === usedShareIds.size}
            onClick={addShare}
          >
            <Plus size={16} />
            {t("allocation.form.addShare")}
          </Button>
          {form.shares.length > 0 && (
            <p className={sharesValid ? "text-xs text-text-muted" : "text-xs text-danger"}>
              {t("allocation.form.percentTotal", { total: sharesTotal })}
            </p>
          )}
        </div>

        {error && <p className="text-sm text-danger">{error}</p>}

        <div className="flex flex-col-reverse gap-2 pt-2 sm:flex-row sm:justify-between">
          {profile ? (
            <Button type="button" variant="ghost" className="text-danger" onClick={handleDelete}>
              <Trash2 size={15} />
              {t("common.delete")}
            </Button>
          ) : (
            <span />
          )}
          <div className="flex flex-col-reverse gap-2 sm:flex-row">
            <Button type="button" variant="ghost" onClick={onClose}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={save.isPending || form.rules.length === 0 || !sharesValid}>
              {save.isPending ? t("common.saving") : t("common.save")}
            </Button>
          </div>
        </div>
      </form>
    </Dialog>
  );
}
