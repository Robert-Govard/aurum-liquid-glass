import { useMemo, useState } from "react";
import { Camera, CreditCard, Pencil, Plus, Trash2 } from "lucide-react";
import { PurchaseDetailsModal } from "@/components/turnover/PurchaseDetailsModal";
import { PurchaseFormModal } from "@/components/turnover/PurchaseFormModal";
import { PurchaseStatusBadge } from "@/components/turnover/PurchaseStatusBadge";
import { TurnoverLayout } from "@/components/turnover/TurnoverLayout";
import { fmtMoney, purchaseGroup, type PurchaseGroup } from "@/components/turnover/turnoverFormat";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { useDeleteTurnoverPurchase, useTurnoverPurchases } from "@/hooks/useTurnover";
import { formatTransactionDate } from "@/lib/format";
import { useTranslation, type TranslationKey } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import type { TurnoverPurchase } from "@/types";

type Filter = "all" | PurchaseGroup;
const FILTERS: Filter[] = ["all", "transit", "stock", "sold", "writeoff"];

export function TurnoverPurchasesPage() {
  const { t } = useTranslation();
  const { data: purchases, isLoading } = useTurnoverPurchases();
  const deletePurchase = useDeleteTurnoverPurchase();
  const [filter, setFilter] = useState<Filter>("all");
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<TurnoverPurchase | null>(null);
  // The unit card reads the unit from the live list, so new photos show at once.
  const [detailsId, setDetailsId] = useState<number | null>(null);
  const details = (purchases ?? []).find((p) => p.id === detailsId) ?? null;

  const visible = useMemo(
    () => (purchases ?? []).filter((p) => filter === "all" || purchaseGroup(p.status) === filter),
    [purchases, filter]
  );

  function open(purchase: TurnoverPurchase | null) {
    setEditing(purchase);
    setModalOpen(true);
  }

  function handleDelete(p: TurnoverPurchase) {
    if (window.confirm(t("turnover.purchase.confirmDelete", { code: p.unit_code }))) deletePurchase.mutate(p.id);
  }

  return (
    <TurnoverLayout>
      <Card>
        <CardHeader>
          <CardTitle>{t("nav.turnoverPurchases")}</CardTitle>
          <Button onClick={() => open(null)}>
            <Plus size={16} />
            {t("common.add")}
          </Button>
        </CardHeader>
        <CardContent>
          <div className="mb-3 flex gap-1 overflow-x-auto pb-1">
            {FILTERS.map((f) => (
              <button
                key={f}
                type="button"
                onClick={() => setFilter(f)}
                className={cn(
                  "shrink-0 rounded-full px-3 py-1 text-xs font-medium",
                  filter === f ? "bg-text-primary text-surface-1" : "bg-surface-2 text-text-secondary"
                )}
              >
                {t(`turnover.purchase.filter.${f}` as TranslationKey)}
              </button>
            ))}
          </div>
          {isLoading ? (
            <p className="py-10 text-center text-sm text-text-muted">{t("common.loading")}</p>
          ) : visible.length === 0 ? (
            <p className="py-10 text-center text-sm text-text-muted">{t("turnover.purchase.empty")}</p>
          ) : (
            <ul className="divide-y divide-gridline">
              {visible.map((p) => (
                <li key={p.id} className="flex items-center gap-3 py-3">
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2">
                      <span className="truncate text-sm font-medium text-text-primary">{p.unit_code}</span>
                      <PurchaseStatusBadge status={p.status} />
                    </div>
                    <p className="truncate text-xs text-text-muted">
                      <button
                        type="button"
                        onClick={() => setDetailsId(p.id)}
                        aria-label={t("turnover.details.open", { name: p.product_name })}
                        className="font-medium text-text-secondary underline decoration-dotted underline-offset-2 hover:text-text-primary"
                      >
                        {p.product_name}
                      </button>
                      {p.photo_ids.length > 0 && (
                        <span className="ml-1 inline-flex items-center gap-0.5 align-middle">
                          <Camera size={11} aria-hidden />
                          {p.photo_ids.length}
                        </span>
                      )}
                      {p.size ? ` · ${p.size}` : ""}
                      {p.quantity > 1 ? ` · ×${p.quantity}` : ""}
                      {p.seller ? ` · ${p.seller}` : ""}
                      {p.paid_date ? ` · ${t("turnover.purchase.paidOn", { date: formatTransactionDate(p.paid_date, true) })}` : ""}
                      {p.paid_earlier ? ` · ${t("turnover.purchase.paidEarlierShort")}` : ""}
                    </p>
                  </div>
                  <span className="flex shrink-0 items-center gap-1.5 text-sm font-medium tabular-nums text-text-primary">
                    {p.payment_transaction_id !== null && (
                      <CreditCard size={13} className="text-text-muted" aria-label={t("turnover.linkedTransaction")} />
                    )}
                    {fmtMoney(p.full_cost)}
                  </span>
                  <span className="flex shrink-0 gap-1">
                    <button type="button" aria-label={t("common.edit")} onClick={() => open(p)} className="rounded-md p-1.5 text-text-muted hover:bg-surface-2 hover:text-text-primary">
                      <Pencil size={15} />
                    </button>
                    <button type="button" aria-label={t("common.delete")} onClick={() => handleDelete(p)} className="rounded-md p-1.5 text-text-muted hover:bg-surface-2 hover:text-danger">
                      <Trash2 size={15} />
                    </button>
                  </span>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
      <PurchaseFormModal open={modalOpen} onClose={() => setModalOpen(false)} purchase={editing} />
      <PurchaseDetailsModal
        purchase={details}
        onClose={() => setDetailsId(null)}
        onEdit={(purchase) => {
          setDetailsId(null);
          open(purchase);
        }}
      />
    </TurnoverLayout>
  );
}
