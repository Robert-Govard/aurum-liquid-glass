import { useEffect, useState } from "react";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { Input, Label } from "@/components/ui/Input";
import { Select } from "@/components/ui/Select";
import { ForecastFields, forecastInput, forecastValuesFrom, type ForecastValues } from "@/components/turnover/ForecastFields";
import { useAccounts } from "@/hooks/useAccounts";
import { useAllocationProfiles } from "@/hooks/useAllocation";
import { useSaveTurnoverSettings } from "@/hooks/useTurnover";
import { useTranslation } from "@/lib/i18n";
import type { TurnoverSettings } from "@/types";

interface Props {
  open: boolean;
  onClose: () => void;
  settings: TurnoverSettings | undefined;
}

interface FormState extends ForecastValues {
  business_account_id: string;
  start_date: string;
  capital_goal: string;
  profit_profile_id: string;
}

function formFrom(settings: TurnoverSettings): FormState {
  return {
    business_account_id: settings.business_account_id === null ? "" : String(settings.business_account_id),
    start_date: settings.start_date ?? "",
    capital_goal: settings.capital_goal,
    profit_profile_id: settings.profit_profile_id === null ? "" : String(settings.profit_profile_id),
    ...forecastValuesFrom(settings),
  };
}

const idOrNull = (value: string) => (value === "" ? null : Number(value));

/** «Оборот» settings: the business account money moves on, the start of
 * accounting, the capital goal, the profile that splits profit, and the
 * forecast parameters. */
export function TurnoverSettingsModal({ open, onClose, settings }: Props) {
  const { t } = useTranslation();
  const save = useSaveTurnoverSettings();
  const { data: accounts } = useAccounts();
  const { data: profiles } = useAllocationProfiles();
  const [form, setForm] = useState<FormState | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (open && settings) {
      setForm(formFrom(settings));
      setError(null);
    }
  }, [open, settings]);

  const set = (key: keyof FormState, value: string) => setForm((prev) => (prev ? { ...prev, [key]: value } : prev));

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    if (!form) return;
    setError(null);
    try {
      await save.mutateAsync({
        business_account_id: idOrNull(form.business_account_id),
        start_date: form.start_date || null,
        capital_goal: form.capital_goal || "0",
        profit_profile_id: idOrNull(form.profit_profile_id),
        ...forecastInput(form),
      });
      onClose();
    } catch {
      setError(t("turnover.saveError"));
    }
  }

  // Only percent profiles can split profit (the backend ignores the others).
  const percentProfiles = (profiles ?? []).filter((p) => p.kind === "percent");

  return (
    <Dialog open={open} onClose={onClose} title={t("turnover.settings.title")}>
      {!form ? (
        <p className="py-6 text-center text-sm text-text-muted">{t("common.loading")}</p>
      ) : (
        <form onSubmit={handleSubmit} className="space-y-3">
          <div>
            <Label htmlFor="ts-account">{t("turnover.settings.account")}</Label>
            <Select id="ts-account" value={form.business_account_id} onChange={(e) => set("business_account_id", e.target.value)}>
              <option value="">{t("turnover.settings.noAccount")}</option>
              {(accounts ?? [])
                .filter((a) => !a.is_archived || String(a.id) === form.business_account_id)
                .map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.name}
                  </option>
                ))}
            </Select>
            <p className="mt-1 text-xs text-text-muted">{t("turnover.settings.accountHint")}</p>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <Label htmlFor="ts-start">{t("turnover.settings.startDate")}</Label>
              <Input id="ts-start" type="date" value={form.start_date} onChange={(e) => set("start_date", e.target.value)} />
            </div>
            <div>
              <Label htmlFor="ts-goal">{t("turnover.settings.goal")}</Label>
              <Input
                id="ts-goal"
                type="number"
                min="0"
                step="0.01"
                inputMode="decimal"
                value={form.capital_goal}
                onChange={(e) => set("capital_goal", e.target.value)}
              />
            </div>
          </div>
          <div>
            <Label htmlFor="ts-profile">{t("turnover.settings.profile")}</Label>
            <Select id="ts-profile" value={form.profit_profile_id} onChange={(e) => set("profit_profile_id", e.target.value)}>
              <option value="">{t("turnover.settings.noProfile")}</option>
              {percentProfiles.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </Select>
            <p className="mt-1 text-xs text-text-muted">{t("turnover.settings.profileHint")}</p>
          </div>
          <p className="pt-2 text-xs font-semibold uppercase tracking-wide text-text-muted">{t("nav.turnoverForecast")}</p>
          <ForecastFields idPrefix="ts" values={form} onChange={set} />
          {error && <p className="text-sm text-danger">{error}</p>}
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="ghost" onClick={onClose}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={save.isPending}>
              {save.isPending ? t("common.saving") : t("common.save")}
            </Button>
          </div>
        </form>
      )}
    </Dialog>
  );
}
