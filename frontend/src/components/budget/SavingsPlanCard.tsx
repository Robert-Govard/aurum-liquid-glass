import { useEffect, useState } from "react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";
import { Input, Label } from "@/components/ui/Input";
import { Select } from "@/components/ui/Select";
import { useSavingsPlan, useUpdateSavingsPlan } from "@/hooks/useSavingsPlan";
import { formatCurrency } from "@/lib/format";
import { useTranslation } from "@/lib/i18n";
import { translateCategoryName } from "@/lib/categoryLabels";
import { cn } from "@/lib/utils";
import type { Budget, SavingsMode, SavingsShares } from "@/types";

interface SavingsPlanCardProps {
  budgets: Budget[];
  /** What the percent budgets share; null = no income (the plan can't run). */
  percentBase: string | null;
}

// Mirrors the server's presets (services/savings_plan_service.py), shown on
// the mode buttons; the shares actually applied always come from the server.
const PRESETS: Partial<Record<SavingsMode, SavingsShares>> = {
  no_cushion: { business: 35, cushion: 45, life: 20 },
  has_cushion: { business: 40, cushion: 25, life: 35 },
};
const MODES: SavingsMode[] = ["manual", "no_cushion", "has_cushion", "goal"];
const ROLES = ["business", "cushion", "life"] as const;
type Role = (typeof ROLES)[number];

/** The savings mode above the budget list: pick how the business, cushion
 * and life budgets get their shares, which budget plays which role, and for
 * a goal its amount and optional date. The server applies it to the
 * budgets' percents and keeps a goal in step with the cushion's balance. */
export function SavingsPlanCard({ budgets, percentBase }: SavingsPlanCardProps) {
  const { t } = useTranslation();
  const { data: plan } = useSavingsPlan();
  const updatePlan = useUpdateSavingsPlan();

  const [mode, setMode] = useState<SavingsMode>("manual");
  const [roles, setRoles] = useState<Record<Role, string>>({ business: "", cushion: "", life: "" });
  const [goalAmount, setGoalAmount] = useState("");
  const [goalDate, setGoalDate] = useState("");
  const [error, setError] = useState<string | null>(null);

  // The draft starts from (and resets to) what the server holds.
  useEffect(() => {
    if (!plan) return;
    setMode(plan.mode);
    setRoles({
      business: plan.business_budget_id != null ? String(plan.business_budget_id) : "",
      cushion: plan.cushion_budget_id != null ? String(plan.cushion_budget_id) : "",
      life: plan.life_budget_id != null ? String(plan.life_budget_id) : "",
    });
    setGoalAmount(plan.goal_amount ? String(Number(plan.goal_amount)) : "");
    setGoalDate(plan.goal_date ?? "");
    setError(null);
  }, [plan]);

  if (!plan) return null;

  const dirty =
    mode !== plan.mode ||
    roles.business !== String(plan.business_budget_id ?? "") ||
    roles.cushion !== String(plan.cushion_budget_id ?? "") ||
    roles.life !== String(plan.life_budget_id ?? "") ||
    goalAmount !== (plan.goal_amount ? String(Number(plan.goal_amount)) : "") ||
    goalDate !== (plan.goal_date ?? "");

  const base = percentBase != null ? Number(percentBase) : null;
  const cushionBudget = budgets.find((budget) => String(budget.id) === roles.cushion);

  /** What the server would refuse, said before the request. */
  function validate(): string | null {
    if (mode === "manual") return null;
    if (base == null) return t("savings.errors.noIncome");
    const picked = ROLES.map((role) => roles[role]);
    if (picked.some((id) => !id)) return t("savings.errors.roles");
    if (new Set(picked).size !== 3) return t("savings.errors.sameBudget");
    if (mode === "goal") {
      if (!(Number(goalAmount) > 0)) return t("savings.errors.goalAmount");
      if (cushionBudget?.account_id == null) return t("savings.errors.noAccount");
    }
    return null;
  }

  async function save() {
    const problem = validate();
    setError(problem);
    if (problem) return;
    try {
      await updatePlan.mutateAsync({
        mode,
        business_budget_id: roles.business ? Number(roles.business) : null,
        cushion_budget_id: roles.cushion ? Number(roles.cushion) : null,
        life_budget_id: roles.life ? Number(roles.life) : null,
        goal_amount: mode === "goal" ? goalAmount : plan!.goal_amount,
        goal_date: mode === "goal" ? goalDate || null : plan!.goal_date,
      });
    } catch {
      setError(t("savings.errors.save"));
    }
  }

  const shares = !dirty ? plan.shares : null;
  const goal = Number(plan.goal_amount ?? 0);
  const saved = Number(plan.saved ?? 0);
  const showProgress = !dirty && plan.mode === "goal" && goal > 0;

  return (
    <Card>
      <CardHeader>
        <CardTitle>{t("savings.title")}</CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          {MODES.map((option) => {
            const preset = PRESETS[option];
            return (
              <button
                key={option}
                type="button"
                aria-pressed={mode === option}
                onClick={() => setMode(option)}
                className={cn(
                  "rounded-xl border px-3 py-2.5 text-left transition-colors",
                  mode === option
                    ? "border-text-primary bg-surface-2 text-text-primary ring-1 ring-text-primary"
                    : "border-border text-text-secondary hover:bg-surface-2",
                )}
              >
                <span className="block text-sm font-medium">{t(`savings.mode.${option}`)}</span>
                <span className="block text-xs text-text-muted">
                  {preset
                    ? `${preset.business} / ${preset.cushion} / ${preset.life}`
                    : t(option === "goal" ? "savings.modeHint.goal" : "savings.modeHint.manual")}
                </span>
              </button>
            );
          })}
        </div>

        {mode !== "manual" && (
          <>
            <div className="grid gap-3 sm:grid-cols-3">
              {ROLES.map((role) => (
                <div key={role}>
                  <Label htmlFor={`savings-role-${role}`}>{t(`savings.role.${role}`)}</Label>
                  <Select
                    id={`savings-role-${role}`}
                    value={roles[role]}
                    onChange={(event) => setRoles((current) => ({ ...current, [role]: event.target.value }))}
                  >
                    <option value="">{t("savings.pickBudget")}</option>
                    {budgets.map((budget) => (
                      <option key={budget.id} value={budget.id}>
                        {translateCategoryName(budget.category_name)}
                      </option>
                    ))}
                  </Select>
                </div>
              ))}
            </div>
            <p className="text-xs text-text-muted">{t("savings.rolesHint")}</p>
          </>
        )}

        {mode === "goal" && (
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <Label htmlFor="savings-goal-amount">{t("savings.goalAmount")}</Label>
              <Input
                id="savings-goal-amount"
                type="number"
                step="0.01"
                min="0.01"
                inputMode="decimal"
                value={goalAmount}
                onChange={(event) => setGoalAmount(event.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="savings-goal-date">{t("savings.goalDate")}</Label>
              <Input
                id="savings-goal-date"
                type="date"
                value={goalDate}
                onChange={(event) => setGoalDate(event.target.value)}
              />
            </div>
            <p className="text-xs text-text-muted sm:col-span-2">
              {t("savings.goalHint", {
                account: cushionBudget?.account_name ?? t("savings.noAccountName"),
              })}
            </p>
          </div>
        )}

        {showProgress && (
          <div className="space-y-1.5">
            <span className="flex h-1.5 overflow-hidden rounded-full bg-surface-2">
              <span
                className="block h-full rounded-full"
                style={{ width: `${Math.min(100, Math.max(0, (saved / goal) * 100))}%`, backgroundColor: "var(--success)" }}
              />
            </span>
            <div className="flex flex-col gap-0.5 text-xs text-text-muted sm:flex-row sm:justify-between">
              <span>
                {saved >= goal
                  ? t("savings.reached", { goal: formatCurrency(goal) })
                  : t("savings.progress", { saved: formatCurrency(saved), goal: formatCurrency(goal) })}
              </span>
              {plan.monthly_to_cushion != null && saved < goal && (
                <span>{t("savings.monthlyNeed", { amount: formatCurrency(Number(plan.monthly_to_cushion)) })}</span>
              )}
            </div>
          </div>
        )}

        {shares && (
          <ul className="grid gap-1 text-sm sm:grid-cols-3">
            {ROLES.map((role) => (
              <li key={role} className="flex justify-between gap-2 rounded-lg bg-surface-2 px-3 py-2 sm:flex-col sm:gap-0">
                <span className="text-text-muted">{t(`savings.role.${role}`)}</span>
                <span className="font-medium tabular-nums text-text-primary">
                  {shares[role]}%
                  {base != null && (
                    <span className="ml-1 font-normal text-text-muted">
                      · {formatCurrency(Math.round(base * shares[role]) / 100)}
                    </span>
                  )}
                </span>
              </li>
            ))}
          </ul>
        )}

        {!dirty && plan.mode !== "manual" && !plan.shares && (
          <p className="text-sm text-text-muted">{t("savings.idle")}</p>
        )}

        {error && <p className="text-sm text-danger">{error}</p>}

        {dirty && (
          <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
            <Button
              type="button"
              variant="ghost"
              onClick={() => {
                // Back to what the server holds.
                updatePlan.reset();
                setMode(plan.mode);
                setRoles({
                  business: String(plan.business_budget_id ?? ""),
                  cushion: String(plan.cushion_budget_id ?? ""),
                  life: String(plan.life_budget_id ?? ""),
                });
                setGoalAmount(plan.goal_amount ? String(Number(plan.goal_amount)) : "");
                setGoalDate(plan.goal_date ?? "");
                setError(null);
              }}
            >
              {t("common.cancel")}
            </Button>
            <Button type="button" onClick={save} disabled={updatePlan.isPending}>
              {updatePlan.isPending ? t("common.saving") : t("savings.apply")}
            </Button>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
