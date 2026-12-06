import { useEffect, useMemo, useState } from "react";
import { ApiError } from "@/api/client";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { Input, Label, Textarea } from "@/components/ui/Input";
import { Select } from "@/components/ui/Select";
import { Switch } from "@/components/ui/Switch";
import { PURCHASE_STATUSES, fmtMoney, todayIso, toNullable } from "@/components/turnover/turnoverFormat";
import { useSaveTurnoverPurchase, useTurnoverProducts, useTurnoverSettings } from "@/hooks/useTurnover";
import { isWebUrl, normalizeWebUrl } from "@/lib/webUrl";
import { useTranslation, type TranslationKey } from "@/lib/i18n";
import type { PurchaseStatus, TurnoverPurchase, TurnoverPurchaseInput } from "@/types";

interface Props {
  open: boolean;
  onClose: () => void;
  purchase: TurnoverPurchase | null;
}

interface FormState {
  product_id: string;
  unit_code: string;
  seller: string;
  ordered_date: string;
  paid_date: string;
  received_date: string;
  listed_date: string;
  write_off_date: string;
  cost: string;
  delivery_cost: string;
  extra_cost: string;
  status: PurchaseStatus;
  paid_earlier: boolean;
  refund_amount: string;
  refund_date: string;
  notes: string;
  size: string;
  quantity: string;
  supplier_url: string;
}

const EMPTY: FormState = {
  product_id: "",
  unit_code: "",
  seller: "",
  ordered_date: "",
  paid_date: "",
  received_date: "",
  listed_date: "",
  write_off_date: "",
  cost: "",
  delivery_cost: "",
  extra_cost: "",
  status: "ordered",
  paid_earlier: false,
  refund_amount: "",
  refund_date: "",
  notes: "",
  size: "",
  quantity: "1",
  supplier_url: "",
};

function fromPurchase(p: TurnoverPurchase): FormState {
  return {
    product_id: String(p.product_id),
    unit_code: p.unit_code,
    seller: p.seller ?? "",
    ordered_date: p.ordered_date ?? "",
    paid_date: p.paid_date ?? "",
    received_date: p.received_date ?? "",
    listed_date: p.listed_date ?? "",
    write_off_date: p.write_off_date ?? "",
    cost: p.cost,
    delivery_cost: Number(p.delivery_cost) ? p.delivery_cost : "",
    extra_cost: Number(p.extra_cost) ? p.extra_cost : "",
    status: p.status,
    paid_earlier: p.paid_earlier,
    refund_amount: p.refund_amount ?? "",
    refund_date: p.refund_date ?? "",
    notes: p.notes ?? "",
    size: p.size ?? "",
    quantity: String(p.quantity),
    supplier_url: p.supplier_url ?? "",
  };
}

function toInput(form: FormState): TurnoverPurchaseInput {
  return {
    product_id: Number(form.product_id),
    unit_code: form.unit_code.trim(),
    seller: toNullable(form.seller),
    ordered_date: toNullable(form.ordered_date),
    paid_date: toNullable(form.paid_date),
    received_date: toNullable(form.received_date),
    listed_date: toNullable(form.listed_date),
    write_off_date: toNullable(form.write_off_date),
    cost: form.cost.trim() || "0",
    delivery_cost: form.delivery_cost.trim() || "0",
    extra_cost: form.extra_cost.trim() || "0",
    status: form.status,
    paid_earlier: form.paid_earlier,
    refund_amount: toNullable(form.refund_amount),
    refund_date: toNullable(form.refund_date),
    notes: toNullable(form.notes),
    size: toNullable(form.size),
    quantity: Math.max(1, Math.floor(Number(form.quantity)) || 1),
    supplier_url: normalizeWebUrl(form.supplier_url),
  };
}

export function PurchaseFormModal({ open, onClose, purchase }: Props) {
  const { t } = useTranslation();
  const { data: products } = useTurnoverProducts();
  const { data: settings } = useTurnoverSettings();
  const save = useSaveTurnoverPurchase();
  const [form, setForm] = useState<FormState>(EMPTY);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    if (purchase) {
      setForm(fromPurchase(purchase));
    } else {
      const first = products?.[0];
      setForm({ ...EMPTY, ordered_date: todayIso(), product_id: first ? String(first.id) : "", unit_code: first?.next_unit_code ?? "" });
    }
    setError(null);
    // Products are read once when the dialog opens, not on every refetch.
  }, [open, purchase]);

  const fullCost = useMemo(
    () => (Number(form.cost) || 0) + (Number(form.delivery_cost) || 0) + (Number(form.extra_cost) || 0),
    [form.cost, form.delivery_cost, form.extra_cost]
  );
  // Size only makes sense for clothing; for other products the field is hidden.
  const isClothing = !!products?.find((p) => String(p.id) === form.product_id)?.is_clothing;
  const isWriteOff = form.status === "lost" || form.status === "returned";
  const movesMoney = !!form.paid_date && !form.paid_earlier && settings?.business_account_id != null;

  function set<K extends keyof FormState>(key: K, value: FormState[K]) {
    setForm((prev) => ({ ...prev, [key]: value }));
  }

  function handleProductChange(value: string) {
    const product = products?.find((p) => String(p.id) === value);
    setForm((prev) => ({
      ...prev,
      product_id: value,
      // Only replace a code the user hasn't typed themselves.
      unit_code: !purchase && product ? product.next_unit_code : prev.unit_code,
    }));
  }

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    const input = toInput(form);
    // Say what is wrong with the link here rather than as a generic save error.
    if (input.supplier_url !== null && !isWebUrl(input.supplier_url)) {
      setError(t("turnover.purchase.badSupplierUrl"));
      return;
    }
    try {
      await save.mutateAsync({ id: purchase?.id ?? null, input });
      onClose();
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        // 409 means either the unit ID is taken or the unit is sold by a sale.
        setError(purchase?.has_sale ? t("turnover.purchase.soldBySale") : t("turnover.purchase.codeTaken"));
      } else {
        setError(t("turnover.saveError"));
      }
    }
  }

  const dateField = (key: keyof FormState, label: TranslationKey) => (
    <div>
      <Label htmlFor={`pu-${key}`}>{t(label)}</Label>
      <Input id={`pu-${key}`} type="date" value={form[key] as string} onChange={(e) => set(key, e.target.value as never)} />
    </div>
  );
  const moneyField = (key: keyof FormState, label: TranslationKey, required = false) => (
    <div>
      <Label htmlFor={`pu-${key}`}>{t(label)}</Label>
      <Input
        id={`pu-${key}`}
        type="number"
        min="0"
        step="0.01"
        inputMode="decimal"
        required={required}
        value={form[key] as string}
        onChange={(e) => set(key, e.target.value as never)}
      />
    </div>
  );

  return (
    <Dialog open={open} onClose={onClose} title={purchase ? t("turnover.purchase.editTitle") : t("turnover.purchase.newTitle")}>
      {(products ?? []).length === 0 ? (
        <p className="text-sm text-text-muted">{t("turnover.purchase.noProducts")}</p>
      ) : (
        <form onSubmit={handleSubmit} className="space-y-3">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <Label htmlFor="pu-product">{t("turnover.product.single")}</Label>
              <Select id="pu-product" value={form.product_id} onChange={(e) => handleProductChange(e.target.value)}>
                {(products ?? []).map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <Label htmlFor="pu-code">{t("turnover.purchase.unitCode")}</Label>
              <Input id="pu-code" required value={form.unit_code} onChange={(e) => set("unit_code", e.target.value)} />
            </div>
            <div>
              <Label htmlFor="pu-status">{t("turnover.purchase.status")}</Label>
              {/* A unit with a completed sale is «Продана» because of that sale —
                  its status changes by returning or deleting the sale. */}
              <Select
                id="pu-status"
                value={form.status}
                disabled={!!purchase?.has_sale}
                onChange={(e) => set("status", e.target.value as PurchaseStatus)}
              >
                {PURCHASE_STATUSES.map((s) => (
                  <option key={s} value={s}>
                    {t(`turnover.status.${s}` as TranslationKey)}
                  </option>
                ))}
              </Select>
              {purchase?.has_sale && <p className="mt-1 text-xs text-text-muted">{t("turnover.purchase.soldBySale")}</p>}
            </div>
            <div>
              <Label htmlFor="pu-seller">{t("turnover.purchase.seller")}</Label>
              <Input id="pu-seller" value={form.seller} onChange={(e) => set("seller", e.target.value)} />
            </div>
            <div>
              <Label htmlFor="pu-quantity">{t("turnover.purchase.quantity")}</Label>
              <Input
                id="pu-quantity"
                type="number"
                min="1"
                step="1"
                inputMode="numeric"
                value={form.quantity}
                onChange={(e) => set("quantity", e.target.value)}
              />
            </div>
            <div className="sm:col-span-2">
              <Label htmlFor="pu-supplier-url">{t("turnover.purchase.supplierUrl")}</Label>
              <Input
                id="pu-supplier-url"
                type="text"
                inputMode="url"
                autoCapitalize="off"
                autoCorrect="off"
                spellCheck={false}
                maxLength={500}
                placeholder="https://"
                value={form.supplier_url}
                onChange={(e) => set("supplier_url", e.target.value)}
              />
            </div>
            {isClothing && (
              <div>
                <Label htmlFor="pu-size">{t("turnover.purchase.size")}</Label>
                <Input id="pu-size" maxLength={20} value={form.size} onChange={(e) => set("size", e.target.value)} placeholder="M" />
              </div>
            )}
          </div>

          <div className="grid grid-cols-3 gap-3">
            {moneyField("cost", "turnover.purchase.cost", true)}
            {moneyField("delivery_cost", "turnover.purchase.delivery")}
            {moneyField("extra_cost", "turnover.purchase.extra")}
          </div>
          <p className="text-xs text-text-muted">{t("turnover.purchase.fullCost", { amount: fmtMoney(fullCost) })}</p>

          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            {dateField("ordered_date", "turnover.purchase.orderedDate")}
            {dateField("paid_date", "turnover.purchase.paidDate")}
            {dateField("received_date", "turnover.purchase.receivedDate")}
            {dateField("listed_date", "turnover.purchase.listedDate")}
          </div>

          <div className="flex items-start justify-between gap-3 rounded-lg bg-surface-2 p-3">
            <div className="min-w-0">
              <p className="text-sm font-medium text-text-primary">{t("turnover.purchase.paidEarlier")}</p>
              <p className="text-xs text-text-muted">
                {form.paid_earlier
                  ? t("turnover.purchase.paidEarlierOn")
                  : movesMoney
                    ? t("turnover.purchase.willCharge", { amount: fmtMoney(fullCost) })
                    : settings?.business_account_id == null
                      ? t("turnover.noAccountHint")
                      : t("turnover.purchase.chargeOnPaidDate")}
              </p>
            </div>
            <Switch checked={form.paid_earlier} onChange={(v) => set("paid_earlier", v)} aria-label={t("turnover.purchase.paidEarlier")} />
          </div>

          {isWriteOff && (
            <div className="grid grid-cols-1 gap-3 rounded-lg border border-border p-3 sm:grid-cols-3">
              {dateField("write_off_date", "turnover.purchase.writeOffDate")}
              {moneyField("refund_amount", "turnover.purchase.refundAmount")}
              {dateField("refund_date", "turnover.purchase.refundDate")}
              <p className="text-xs text-text-muted sm:col-span-3">{t("turnover.purchase.refundHint")}</p>
            </div>
          )}

          <div>
            <Label htmlFor="pu-notes">{t("turnover.purchase.comment")}</Label>
            <Textarea id="pu-notes" rows={3} value={form.notes} onChange={(e) => set("notes", e.target.value)} />
          </div>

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
