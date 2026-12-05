import { useState } from "react";
import { Pencil, Plus, Trash2 } from "lucide-react";
import { SaleFormModal } from "@/components/turnover/SaleFormModal";
import { TurnoverLayout } from "@/components/turnover/TurnoverLayout";
import { fmtMoney } from "@/components/turnover/turnoverFormat";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { useDeleteTurnoverSale, useTurnoverSales } from "@/hooks/useTurnover";
import { formatTransactionDate } from "@/lib/format";
import { useTranslation } from "@/lib/i18n";
import type { TurnoverSale } from "@/types";

export function TurnoverSalesPage() {
  const { t } = useTranslation();
  const { data: sales, isLoading } = useTurnoverSales();
  const deleteSale = useDeleteTurnoverSale();
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<TurnoverSale | null>(null);

  function open(sale: TurnoverSale | null) {
    setEditing(sale);
    setModalOpen(true);
  }

  function handleDelete(sale: TurnoverSale) {
    if (window.confirm(t("turnover.sale.confirmDelete", { code: sale.unit_code }))) deleteSale.mutate(sale.id);
  }

  return (
    <TurnoverLayout>
      <Card>
        <CardHeader>
          <CardTitle>{t("nav.turnoverSales")}</CardTitle>
          <Button onClick={() => open(null)}>
            <Plus size={16} />
            {t("common.add")}
          </Button>
        </CardHeader>
        <CardContent>
          {isLoading ? (
            <p className="py-10 text-center text-sm text-text-muted">{t("common.loading")}</p>
          ) : (sales ?? []).length === 0 ? (
            <p className="py-10 text-center text-sm text-text-muted">{t("turnover.sale.empty")}</p>
          ) : (
            <ul className="divide-y divide-gridline">
              {(sales ?? []).map((s) => {
                const profit = Number(s.net_profit);
                return (
                  <li key={s.id} className="flex items-center gap-3 py-3">
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-2">
                        <span className="truncate text-sm font-medium text-text-primary">{s.unit_code}</span>
                        {s.status === "returned" && (
                          <Badge className="bg-danger/15 text-danger">{t("turnover.sale.status.returned")}</Badge>
                        )}
                      </div>
                      <p className="truncate text-xs text-text-muted">
                        {s.product_name} · {formatTransactionDate(s.sale_date, true)}
                        {s.margin !== null ? ` · ${t("turnover.marginShort", { value: Math.round(Number(s.margin) * 100) })}` : ""}
                      </p>
                    </div>
                    <div className="shrink-0 text-right">
                      <p className="text-sm font-medium tabular-nums text-text-primary">{fmtMoney(s.revenue)}</p>
                      <p className={`text-xs tabular-nums ${profit < 0 ? "text-danger" : "text-success"}`}>
                        {profit > 0 ? "+" : ""}
                        {fmtMoney(profit)}
                      </p>
                    </div>
                    <span className="flex shrink-0 gap-1">
                      <button type="button" aria-label={t("common.edit")} onClick={() => open(s)} className="rounded-md p-1.5 text-text-muted hover:bg-surface-2 hover:text-text-primary">
                        <Pencil size={15} />
                      </button>
                      <button type="button" aria-label={t("common.delete")} onClick={() => handleDelete(s)} className="rounded-md p-1.5 text-text-muted hover:bg-surface-2 hover:text-danger">
                        <Trash2 size={15} />
                      </button>
                    </span>
                  </li>
                );
              })}
            </ul>
          )}
        </CardContent>
      </Card>
      <SaleFormModal open={modalOpen} onClose={() => setModalOpen(false)} sale={editing} />
    </TurnoverLayout>
  );
}
