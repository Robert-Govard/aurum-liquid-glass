import { AccountList } from "@/components/accounts/AccountList";
import { bankColor, groupAccountsByBank } from "@/lib/banks";
import { formatCurrencyExact } from "@/lib/format";
import { useTranslation } from "@/lib/i18n";
import type { AccountWithBalance } from "@/types";

interface AccountBankGroupsProps {
  items: AccountWithBalance[];
  onEdit: (account: AccountWithBalance) => void;
  onToggleArchived: (account: AccountWithBalance) => void;
  onDelete: (account: AccountWithBalance) => void;
}

/** The Accounts list split into one block per bank, each with its own total.
 * With no bank set on any account it is the plain list, as before. */
export function AccountBankGroups({ items, onEdit, onToggleArchived, onDelete }: AccountBankGroupsProps) {
  const { t } = useTranslation();
  const groups = groupAccountsByBank(items);

  if (groups.length <= 1 && !groups[0]?.bank) {
    return <AccountList items={items} onEdit={onEdit} onToggleArchived={onToggleArchived} onDelete={onDelete} />;
  }

  return (
    <div className="space-y-5">
      {groups.map((group) => (
        <section key={group.key || "_none"}>
          <header className="flex items-center gap-2 border-b border-gridline pb-2">
            <span
              className="h-2.5 w-2.5 shrink-0 rounded-full"
              style={{ backgroundColor: group.bank ? bankColor(group.bank) : "var(--surface-2)" }}
            />
            <span className="min-w-0 flex-1 truncate text-sm font-semibold text-text-primary">
              {group.bank ?? t("account.bank.none")}
            </span>
            <span className="shrink-0 text-right text-sm font-semibold tabular-nums text-text-primary">
              {formatCurrencyExact(group.total)}
              {group.hasExcluded && (
                <span className="block text-[11px] font-normal leading-tight text-text-muted">
                  {t("account.bank.partlyExcluded")}
                </span>
              )}
            </span>
          </header>
          <AccountList items={group.accounts} onEdit={onEdit} onToggleArchived={onToggleArchived} onDelete={onDelete} />
        </section>
      ))}
    </div>
  );
}
