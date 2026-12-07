import { useMemo, useState } from "react";
import { Plus } from "lucide-react";
import { AccountBankGroups } from "@/components/accounts/AccountBankGroups";
import { AccountFormModal } from "@/components/accounts/AccountFormModal";
import { StatCard } from "@/components/dashboard/StatCard";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Switch } from "@/components/ui/Switch";
import { useAccounts, useDeleteAccount, useUpdateAccount } from "@/hooks/useAccounts";
import { formatCurrencyExact } from "@/lib/format";
import { useTranslation } from "@/lib/i18n";
import type { AccountWithBalance } from "@/types";

export function AccountsPage() {
  const { t } = useTranslation();
  const [showArchived, setShowArchived] = useState(false);
  const { data: accounts, isLoading } = useAccounts(showArchived);
  const updateAccount = useUpdateAccount();
  const deleteAccount = useDeleteAccount();

  const [modalOpen, setModalOpen] = useState(false);
  const [editingAccount, setEditingAccount] = useState<AccountWithBalance | null>(null);

  // "Total on accounts": active accounts only, minus the ones the user
  // switched off via "Count toward the total" — archived accounts never
  // count, even while "Show archived" is on.
  const total = useMemo(() => {
    const active = (accounts ?? []).filter((account) => !account.is_archived);
    const included = active.filter((account) => account.include_in_total);
    return {
      sum: included.reduce((acc, account) => acc + Number(account.balance), 0),
      excludedNames: active.filter((account) => !account.include_in_total).map((account) => account.name),
    };
  }, [accounts]);

  function openCreateModal() {
    setEditingAccount(null);
    setModalOpen(true);
  }

  function openEditModal(account: AccountWithBalance) {
    setEditingAccount(account);
    setModalOpen(true);
  }

  function handleToggleArchived(account: AccountWithBalance) {
    updateAccount.mutate({ id: account.id, input: { is_archived: !account.is_archived } });
  }

  function handleDelete(account: AccountWithBalance) {
    if (window.confirm(t("account.confirmDelete", { name: account.name }))) {
      deleteAccount.mutate(account.id);
    }
  }

  return (
    <div className="space-y-5">
      {!isLoading && (accounts?.length ?? 0) > 0 && (
        <StatCard
          label={t("account.total.label")}
          value={formatCurrencyExact(total.sum)}
          caption={
            total.excludedNames.length > 0
              ? t("account.total.excluded", { names: total.excludedNames.join(", ") })
              : t("account.total.allIncluded")
          }
          tone={total.sum < 0 ? "danger" : "default"}
        />
      )}

      <Card>
        <CardHeader>
          <CardTitle>{t("nav.accounts")}</CardTitle>
          <Button onClick={openCreateModal}>
            <Plus size={16} />
            {t("common.add")}
          </Button>
        </CardHeader>
        <CardContent>
          <div className="mb-3 flex items-center gap-2 text-xs text-text-muted">
            <Switch checked={showArchived} onChange={setShowArchived} aria-label={t("account.showArchived")} />
            {t("account.showArchived")}
          </div>
          {isLoading ? (
            <p className="py-10 text-center text-sm text-text-muted">{t("common.loading")}</p>
          ) : (
            <AccountBankGroups
              items={accounts ?? []}
              onEdit={openEditModal}
              onToggleArchived={handleToggleArchived}
              onDelete={handleDelete}
            />
          )}
        </CardContent>
      </Card>

      <AccountFormModal open={modalOpen} onClose={() => setModalOpen(false)} account={editingAccount} />
    </div>
  );
}
