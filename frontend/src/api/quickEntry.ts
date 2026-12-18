import { api } from "@/api/client";
import type { QuickEntryStatus } from "@/types";

// Quick entry: the personal key an iPhone shortcut uses to record an
// expense (POST /api/quick/expense) — see backend routes/quick.py.
export function fetchQuickEntryStatus() {
  return api.get<QuickEntryStatus>("/quick/token");
}

// Issues a new key (the old one stops working); the raw key comes back once.
export function issueQuickEntryToken() {
  return api.post<{ token: string }>("/quick/token", {});
}

export function revokeQuickEntryToken() {
  return api.delete<void>("/quick/token");
}

export function updateQuickEntrySettings(quick_account_id: number | null) {
  return api.patch<QuickEntryStatus>("/quick/settings", { quick_account_id });
}
