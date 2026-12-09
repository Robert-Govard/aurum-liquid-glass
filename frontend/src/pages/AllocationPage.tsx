import { useEffect, useMemo, useState } from "react";
import { Pencil, Plus } from "lucide-react";
import { useSearchParams } from "react-router-dom";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";
import { Input, Label } from "@/components/ui/Input";
import { Select } from "@/components/ui/Select";
import { AllocationLines, type AllocationLineView } from "@/components/allocation/AllocationLines";
import { AllocationProfileModal } from "@/components/allocation/AllocationProfileModal";
import { useAccounts } from "@/hooks/useAccounts";
import { useAllocationPreview, useAllocationProfiles, useApplyAllocation } from "@/hooks/useAllocation";
import { ApiError } from "@/api/client";
import { formatCurrency } from "@/lib/format";
import { useTranslation } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import type { AllocationProfile } from "@/types";

const DEBOUNCE_MS = 300;

function todayIso(): string {
  const now = new Date();
  const local = new Date(now.getTime() - now.getTimezoneOffset() * 60_000);
  return local.toISOString().slice(0, 10);
}

/** Money as the API stores it: two decimals. Extra digits typed by the user
 * would otherwise be rejected (422) by the server's precision check. */
function toMoney(value: string): string {
  const numeric = Number(value);
  return Number.isFinite(numeric) ? (Math.round(numeric * 100) / 100).toFixed(2) : value;
}

function useDebounced<T>(value: T, delay: number): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(value), delay);
    return () => window.clearTimeout(timer);
  }, [value, delay]);
  return debounced;
}

export function AllocationPage() {
  const { t } = useTranslation();
  const { data: profiles, isLoading: profilesLoading } = useAllocationProfiles();
  const { data: accounts } = useAccounts();
  const apply = useApplyAllocation();

  // «Оборот» links here with ?amount=<month's profit>&profile=<id> so the
  // split opens pre-filled; both are only a starting point the user edits.
  const [searchParams] = useSearchParams();
  const [amount, setAmount] = useState(() => {
    const fromLink = Number(searchParams.get("amount"));
    return fromLink > 0 ? fromLink.toFixed(2) : "";
  });
  const [profileId, setProfileId] = useState<number | null>(() => Number(searchParams.get("profile")) || null);
  const [sourceId, setSourceId] = useState<string>("");
  const [values, setValues] = useState<Record<number, string>>({});
  const [message, setMessage] = useState<{ kind: "ok" | "error"; text: string } | null>(null);
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<AllocationProfile | null>(null);

  const activeAccounts = useMemo(() => (accounts ?? []).filter((account) => !account.is_archived), [accounts]);

  // Default selections once data arrives: the first profile, and the first
  // active checking account (where income usually lands) as the source.
  useEffect(() => {
    if (!profiles?.length) return;
    if (profileId === null || !profiles.some((profile) => profile.id === profileId)) setProfileId(profiles[0].id);
  }, [profiles, profileId]);
  useEffect(() => {
    if (sourceId || activeAccounts.length === 0) return;
    const checking = activeAccounts.find((account) => account.type === "checking");
    setSourceId(String((checking ?? activeAccounts[0]).id));
  }, [activeAccounts, sourceId]);

  const debouncedAmount = useDebounced(amount.trim(), DEBOUNCE_MS);
  const { data: preview, isFetching, isPlaceholderData } = useAllocationPreview(profileId, toMoney(debouncedAmount));
  const hasAmount = Number(debouncedAmount) > 0;
  const profile = profiles?.find((item) => item.id === profileId) ?? null;

  const lines: AllocationLineView[] = useMemo(() => {
    if (!preview || !hasAmount) return [];
    const rows: AllocationLineView[] = preview.lines.map((line) => ({ ...line, isRemainder: false }));
    // Shares of the leftover on accounts that aren't rules get rows of their
    // own; a share on a rule's account is already inside that line.
    for (const share of preview.remainder_lines) {
      if (share.in_rules || Number(share.amount) <= 0) continue;
      rows.push({
        account_id: share.account_id,
        account_name: share.account_name,
        goal_id: null,
        planned: null,
        percent: share.percent,
        already: null,
        isRemainder: true,
        account_archived: false,
      });
    }
    return rows;
  }, [preview, hasAmount]);

  // Every fresh preview resets the editable amounts to its suggestion.
  useEffect(() => {
    if (!preview) return;
    const next: Record<number, string> = {};
    for (const line of preview.lines) next[line.account_id] = String(Number(line.suggested));
    for (const share of preview.remainder_lines) {
      if (!share.in_rules && Number(share.amount) > 0) next[share.account_id] = String(Number(share.amount));
    }
    setValues(next);
  }, [preview]);

  const total = Number(debouncedAmount) || 0;
  // The leftover after every plan, as the profile's shares split it.
  const surplusLines = preview?.remainder_lines.filter((share) => Number(share.amount) > 0) ?? [];
  const surplusTotal = surplusLines.reduce((sum, share) => sum + Number(share.amount), 0);
  const allocated = lines.reduce((sum, line) => sum + (Number(values[line.account_id]) || 0), 0);
  const left = Math.round((total - allocated) * 100) / 100;
  const sourceInLines = lines.some(
    (line) => String(line.account_id) === sourceId && (Number(values[line.account_id]) || 0) > 0
  );
  // The preview on screen must match exactly what's typed and selected right
  // now: a placeholder (previous) preview, an in-flight refetch, a pending
  // debounce or another profile's data would post a stale split.
  const previewIsCurrent =
    Boolean(preview) &&
    !isFetching &&
    !isPlaceholderData &&
    amount.trim() === debouncedAmount &&
    preview?.profile_id === profileId;
  const allNonNegative = lines.every((line) => (Number(values[line.account_id]) || 0) >= 0);
  const canApply =
    previewIsCurrent &&
    hasAmount &&
    allocated > 0 &&
    left >= 0 &&
    allNonNegative &&
    Boolean(sourceId) &&
    !sourceInLines &&
    !apply.isPending;

  async function handleApply() {
    setMessage(null);
    try {
      const result = await apply.mutateAsync({
        source_account_id: Number(sourceId),
        date: todayIso(),
        note: t("allocation.note"),
        lines: lines
          .filter((line) => !line.account_archived)
          .map((line) => ({
          account_id: line.account_id,
            amount: toMoney(values[line.account_id] || "0"),
            goal_id: line.goal_id,
          })),
      });
      setAmount("");
      setMessage({
        kind: "ok",
        text: t("allocation.applied", {
          transfers: result.transfers_created,
          contributions: result.contributions_created,
        }),
      });
    } catch (err) {
      setMessage({ kind: "error", text: err instanceof ApiError ? err.message : t("allocation.applyError") });
    }
  }

  function openModal(target: AllocationProfile | null) {
    setEditing(target);
    setModalOpen(true);
  }

  return (
    <div className="space-y-5">
      <Card>
        <CardHeader>
          <CardTitle>{t("nav.allocation")}</CardTitle>
          <div className="flex gap-2">
            {profile && (
              <Button variant="secondary" onClick={() => openModal(profile)} aria-label={t("allocation.editProfile")}>
                <Pencil size={15} />
                <span className="hidden sm:inline">{t("allocation.editProfile")}</span>
              </Button>
            )}
            <Button onClick={() => openModal(null)} aria-label={t("allocation.newProfile")}>
              <Plus size={16} />
              <span className="hidden sm:inline">{t("allocation.newProfile")}</span>
            </Button>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          {profilesLoading ? (
            <p className="py-10 text-center text-sm text-text-muted">{t("common.loading")}</p>
          ) : !profiles?.length ? (
            <div className="py-8 text-center">
              <p className="text-sm text-text-muted">{t("allocation.empty")}</p>
              <Button className="mt-4" onClick={() => openModal(null)}>
                <Plus size={16} />
                {t("allocation.newProfile")}
              </Button>
            </div>
          ) : (
            <>
              <div className="flex flex-wrap gap-1.5" role="tablist">
                {profiles.map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    role="tab"
                    aria-selected={item.id === profileId}
                    onClick={() => setProfileId(item.id)}
                    className={cn(
                      "rounded-full px-3 py-1.5 text-sm transition-colors",
                      item.id === profileId
                        ? "bg-text-primary text-surface-1"
                        : "bg-surface-2 text-text-secondary hover:text-text-primary"
                    )}
                  >
                    {item.name}
                  </button>
                ))}
              </div>
              {profile && <p className="text-xs text-text-muted">{t(`allocation.kindHint.${profile.kind}`)}</p>}

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <Label htmlFor="allocation-amount">{t("allocation.amountLabel")}</Label>
                  <Input
                    id="allocation-amount"
                    type="number"
                    inputMode="decimal"
                    min="0"
                    step="0.01"
                    placeholder="0"
                    className="h-11 text-lg tabular-nums"
                    value={amount}
                    onChange={(event) => {
                      setAmount(event.target.value);
                      setMessage(null);
                    }}
                  />
                </div>
                <div>
                  <Label htmlFor="allocation-source">{t("allocation.sourceLabel")}</Label>
                  <Select id="allocation-source" value={sourceId} onChange={(event) => setSourceId(event.target.value)}>
                    {activeAccounts.map((account) => (
                      <option key={account.id} value={account.id}>
                        {account.name} · {formatCurrency(account.balance)}
                      </option>
                    ))}
                  </Select>
                </div>
              </div>

              {hasAmount && preview && (
                <div className={cn("transition-opacity", isFetching && "opacity-60")}>
                  <AllocationLines
                    kind={preview.kind}
                    lines={lines}
                    total={total}
                    values={values}
                    onChange={(accountId, value) => setValues((prev) => ({ ...prev, [accountId]: value }))}
                  />
                  <div className="mt-3 space-y-1 border-t border-gridline pt-3 text-sm">
                    <div className="flex justify-between">
                      <span className="text-text-secondary">{t("allocation.allocated")}</span>
                      <span className="tabular-nums text-text-primary">
                        {formatCurrency(allocated)} / {formatCurrency(total)}
                      </span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-text-secondary">{t("allocation.left")}</span>
                      <span className={cn("tabular-nums", left < 0 ? "text-danger" : "text-text-primary")}>
                        {formatCurrency(left)}
                      </span>
                    </div>
                    {surplusTotal > 0 && (
                      <div>
                        <div className="flex justify-between">
                          <span className="text-text-secondary">{t("allocation.surplusTotal")}</span>
                          <span className="tabular-nums text-text-primary">{formatCurrency(surplusTotal)}</span>
                        </div>
                        <p className="text-xs text-text-muted">
                          {surplusLines
                            .map((share) =>
                              t("allocation.surplusPart", {
                                name: share.account_name,
                                percent: Number(share.percent),
                                amount: formatCurrency(share.amount),
                              })
                            )
                            .join(" · ")}
                        </p>
                      </div>
                    )}
                    {left < 0 && <p className="text-xs text-danger">{t("allocation.overAllocated")}</p>}
                    {sourceInLines && <p className="text-xs text-danger">{t("allocation.sourceInLines")}</p>}
                    {lines.some((line) => line.account_archived) && (
                      <p className="text-xs text-text-muted">{t("allocation.archivedHint")}</p>
                    )}
                  </div>
                </div>
              )}

              {message && (
                <p className={cn("text-sm", message.kind === "ok" ? "text-success" : "text-danger")}>{message.text}</p>
              )}

              <Button className="h-11 w-full" disabled={!canApply} onClick={handleApply}>
                {apply.isPending ? t("common.saving") : t("allocation.apply")}
              </Button>
            </>
          )}
        </CardContent>
      </Card>

      <AllocationProfileModal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        profile={editing}
        onSaved={(id) => setProfileId(id)}
      />
    </div>
  );
}
