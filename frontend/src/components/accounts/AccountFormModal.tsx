import { useEffect, useState } from "react";
import { ApiError } from "@/api/client";
import { Dialog } from "@/components/ui/Dialog";
import { Button } from "@/components/ui/Button";
import { Input, Label } from "@/components/ui/Input";
import { Select } from "@/components/ui/Select";
import { Switch } from "@/components/ui/Switch";
import { useCreateAccount, useUpdateAccount } from "@/hooks/useAccounts";
import { KNOWN_BANKS, bankColor } from "@/lib/banks";
import { useTranslation, type TranslationKey } from "@/lib/i18n";
import type { AccountType, AccountWithBalance } from "@/types";

interface AccountFormModalProps {
  open: boolean;
  onClose: () => void;
  account?: AccountWithBalance | null;
}

const ACCOUNT_TYPES: AccountType[] = ["checking", "savings", "credit_card", "cash", "investment", "other"];

const EMPTY_FORM = { name: "", type: "checking" as AccountType, include_in_total: true, bank: "" };

export function AccountFormModal({ open, onClose, account }: AccountFormModalProps) {
  const { t } = useTranslation();
  const createAccount = useCreateAccount();
  const updateAccount = useUpdateAccount();

  const [form, setForm] = useState(EMPTY_FORM);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setForm(
      account
        ? {
            name: account.name,
            type: account.type,
            include_in_total: account.include_in_total,
            bank: account.bank ?? "",
          }
        : EMPTY_FORM
    );
    setError(null);
  }, [open, account]);

  const isSaving = createAccount.isPending || updateAccount.isPending;

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);

    try {
      if (account) {
        await updateAccount.mutateAsync({ id: account.id, input: form });
      } else {
        await createAccount.mutateAsync(form);
      }
      onClose();
    } catch (err) {
      setError(err instanceof ApiError && err.status === 402 ? t("premium.limitReached") : t("account.form.saveError"));
    }
  }

  return (
    <Dialog open={open} onClose={onClose} title={account ? t("account.form.editTitle") : t("account.form.newTitle")}>
      <form onSubmit={handleSubmit} className="space-y-3">
        <div>
          <Label htmlFor="account-name">{t("account.form.nameLabel")}</Label>
          <Input
            id="account-name"
            required
            placeholder={t("account.form.namePlaceholder")}
            value={form.name}
            onChange={(event) => setForm((prev) => ({ ...prev, name: event.target.value }))}
          />
        </div>

        <div>
          <Label htmlFor="account-type">{t("account.form.typeLabel")}</Label>
          <Select
            id="account-type"
            value={form.type}
            onChange={(event) => setForm((prev) => ({ ...prev, type: event.target.value as AccountType }))}
          >
            {ACCOUNT_TYPES.map((type) => (
              <option key={type} value={type}>
                {t(`account.type.${type}` as TranslationKey)}
              </option>
            ))}
          </Select>
        </div>

        <div>
          <Label htmlFor="account-bank">{t("account.form.bankLabel")}</Label>
          <div className="relative">
            <span
              className="pointer-events-none absolute left-3 top-1/2 h-2.5 w-2.5 -translate-y-1/2 rounded-full"
              style={{ backgroundColor: form.bank.trim() ? bankColor(form.bank) : "var(--surface-2)" }}
            />
            <Input
              id="account-bank"
              list="account-bank-options"
              maxLength={60}
              autoComplete="off"
              placeholder={t("account.form.bankPlaceholder")}
              value={form.bank}
              onChange={(event) => setForm((prev) => ({ ...prev, bank: event.target.value }))}
              className="pl-8"
            />
            <datalist id="account-bank-options">
              {KNOWN_BANKS.map((bank) => (
                <option key={bank.name} value={bank.name} />
              ))}
            </datalist>
          </div>
        </div>

        <div className="flex items-center justify-between gap-3">
          <span className="text-xs font-medium text-text-secondary">{t("account.form.includeInTotal")}</span>
          <Switch
            checked={form.include_in_total}
            onChange={(checked) => setForm((prev) => ({ ...prev, include_in_total: checked }))}
            aria-label={t("account.form.includeInTotal")}
          />
        </div>

        {error && <p className="text-sm text-danger">{error}</p>}

        <div className="flex justify-end gap-2 pt-2">
          <Button type="button" variant="ghost" onClick={onClose}>
            {t("common.cancel")}
          </Button>
          <Button type="submit" disabled={isSaving}>
            {isSaving ? t("common.saving") : t("common.save")}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
