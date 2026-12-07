import type { AccountWithBalance } from "@/types";

/** Banks offered as suggestions in the account form. The user can type any
 * other name; a known name only adds its brand colour to the dot next to it
 * (no logos). Matching is case-insensitive. */
export const KNOWN_BANKS: { name: string; color: string }[] = [
  { name: "Альфа-Банк", color: "#EF3124" },
  { name: "Сбер", color: "#21A038" },
  { name: "Т-Банк", color: "#FFDD2D" },
  { name: "ВТБ", color: "#0A2896" },
  { name: "Газпромбанк", color: "#0F3B82" },
  { name: "Райффайзенбанк", color: "#FFE600" },
  { name: "Озон Банк", color: "#005BFF" },
  { name: "Яндекс Банк", color: "#FC3F1D" },
  { name: "МТС Банк", color: "#E30611" },
  { name: "Почта Банк", color: "#2F2A8A" },
];

const KNOWN_BY_KEY = new Map(KNOWN_BANKS.map((bank) => [bankKey(bank.name), bank]));

/** Grouping key: trimmed and lower-cased, so "альфа-банк" and "Альфа-Банк "
 * land in one group. "" = no bank. */
export function bankKey(name: string | null): string {
  return (name ?? "").trim().toLowerCase();
}

export function bankColor(name: string | null): string {
  return KNOWN_BY_KEY.get(bankKey(name))?.color ?? "var(--text-muted)";
}

export interface BankGroup {
  key: string;
  /** A known bank's own spelling, else as typed on the first account of
   * the group; null = no bank. */
  bank: string | null;
  accounts: AccountWithBalance[];
  /** Balance of the group's active accounts that count toward the total. */
  total: number;
  /** Some active account in the group is excluded from the total. */
  hasExcluded: boolean;
}

/** Accounts grouped by bank: groups by total, largest first; accounts
 * without a bank go last. Archived accounts stay in their bank's group but
 * never count toward its total (same rule as the page's grand total). */
export function groupAccountsByBank(items: AccountWithBalance[]): BankGroup[] {
  const groups = new Map<string, BankGroup>();
  for (const account of items) {
    const key = bankKey(account.bank);
    let group = groups.get(key);
    if (!group) {
      const bank = key ? (KNOWN_BY_KEY.get(key)?.name ?? account.bank!.trim()) : null;
      group = { key, bank, accounts: [], total: 0, hasExcluded: false };
      groups.set(key, group);
    }
    group.accounts.push(account);
    if (account.is_archived) continue;
    if (account.include_in_total) group.total += Number(account.balance);
    else group.hasExcluded = true;
  }
  return [...groups.values()].sort((a, b) => {
    if (!a.key !== !b.key) return a.key ? -1 : 1;
    return b.total - a.total;
  });
}
