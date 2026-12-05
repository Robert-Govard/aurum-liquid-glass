import { useEffect, useMemo, useState } from "react";
import { ApiError } from "@/api/client";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { Input, Label } from "@/components/ui/Input";
import { Select } from "@/components/ui/Select";
import { fmtMoney, todayIso, toNullable } from "@/components/turnover/turnoverFormat";
import { useSaveTurnoverSale, useTurnoverPurchases } from "@/hooks/useTurnover";
import { useTranslation } from "@/lib/i18n";
import type { SaleStatus, TurnoverSale } from "@/types";

interface Props {
  open: boolean;
  onClose: () => void;
  sale: TurnoverSale | null;
}

const EMPTY = {
  purchase_id: "",
  sale_date: "",
  price: "",
  commission: "",
  buyer_delivery: "",
  other_costs: "",
  status: "completed" as SaleStatus,
  notes: "",
};

export function SaleFormModal({ open, onClose, sale }: Props) {
  const { t } = useTranslation();
  const { data: purchases } = useTurnoverPurchases();
  const save = useSaveTurnoverSale();
  const [form, setForm] = useState(EMPTY);
  const [error, setError] = useState<string | null>(null);

  // A new sale can only pick a unit that is paid or in stock and not sold,
  // lost or returned; an existing sale keeps its own unit.
  const sellable = useMemo(
    () =>
      (purchases ?? []).filter(
        (p) => (sale && p.id === sale.purchase_id) || (!p.has_sale && !["sold", "lost", "returned"].includes(p.status))
      ),
    [purchases, sale]
  );

  useEffect(() => {
    if (!open) return;
    setForm(
      sale
        ? {
            purchase_id: String(sale.purchase_id),
            sale_date: sale.sale_date,
            price: sale.price,
            commission: Number(sale.commission) ? sale.commission : "",
            buyer_delivery: Number(sale.buyer_delivery) ? sale.buyer_delivery : "",
            other_costs: Number(sale.other_costs) ? sale.other_costs : "",
            status: sale.status,
            notes: sale.notes ?? "",
          }
        : { ...EMPTY, sale_date: todayIso(), purchase_id: sellable[0] ? String(sellable[0].id) : "" }
    );
    setError(null);
  }, [open, sale]);

  const unit = (purchases ?? []).find((p) => String(p.id) === form.purchase_id);
  const costs = (Number(form.commission) || 0) + (Number(form.buyer_delivery) || 0) + (Number(form.other_costs) || 0);
  const profit =
    form.status === "completed" ? (Number(form.price) || 0) - costs - Number(unit?.full_cost ?? 0) : -costs;

  const set = (key: keyof typeof EMPTY) => (event: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
    setForm((prev) => ({ ...prev, [key]: event.target.value }));

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      await save.mutateAsync({
        id: sale?.id ?? null,
        input: {
          purchase_id: Number(form.purchase_id),
          sale_date: form.sale_date,
          price: form.price.trim() || "0",
          commission: form.commission.trim() || "0",
          buyer_delivery: form.buyer_delivery.trim() || "0",
          other_costs: form.other_costs.trim() || "0",
          status: form.status,
          notes: toNullable(form.notes),
        },
      });
      onClose();
    } catch (err) {
      setError(err instanceof ApiError && err.status === 409 ? t("turnover.sale.notSellable") : t("turnover.saveError"));
    }
  }

  const moneyInput = (key: keyof typeof EMPTY, label: string, required = false) => (
    <div>
      <Label htmlFor={`sa-${key}`}>{label}</Label>
      <Input id={`sa-${key}`} type="number" min="0" step="0.01" inputMode="decimal" required={required} value={form[key]} onChange={set(key)} />
    </div>
  );

  return (
    <Dialog open={open} onClose={onClose} title={sale ? t("turnover.sale.editTitle") : t("turnover.sale.newTitle")}>
      {sellable.length === 0 ? (
        <p className="text-sm text-text-muted">{t("turnover.sale.nothingToSell")}</p>
      ) : (
        <form onSubmit={handleSubmit} className="space-y-3">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <Label htmlFor="sa-unit">{t("turnover.sale.unit")}</Label>
              <Select id="sa-unit" value={form.purchase_id} onChange={set("purchase_id")} disabled={!!sale}>
                {sellable.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.unit_code} · {p.product_name}
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <Label htmlFor="sa-date">{t("turnover.sale.date")}</Label>
              <Input id="sa-date" type="date" required value={form.sale_date} onChange={set("sale_date")} />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            {moneyInput("price", t("turnover.sale.price"), true)}
            {moneyInput("commission", t("turnover.sale.commission"))}
            {moneyInput("buyer_delivery", t("turnover.sale.buyerDelivery"))}
            {moneyInput("other_costs", t("turnover.sale.otherCosts"))}
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <Label htmlFor="sa-status">{t("turnover.sale.status")}</Label>
              <Select id="sa-status" value={form.status} onChange={set("status")}>
                <option value="completed">{t("turnover.sale.status.completed")}</option>
                <option value="returned">{t("turnover.sale.status.returned")}</option>
              </Select>
            </div>
            <div>
              <Label htmlFor="sa-notes">{t("turnover.notes")}</Label>
              <Input id="sa-notes" value={form.notes} onChange={set("notes")} />
            </div>
          </div>
          <p className="rounded-lg bg-surface-2 p-3 text-xs text-text-secondary">
            {t("turnover.sale.preview", { cost: fmtMoney(unit?.full_cost ?? 0), profit: fmtMoney(profit) })}
          </p>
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
