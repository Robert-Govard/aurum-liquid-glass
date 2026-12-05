import { useState } from "react";
import { Pencil, Plus, Trash2 } from "lucide-react";
import { ApiError } from "@/api/client";
import { ProductFormModal } from "@/components/turnover/ProductFormModal";
import { TurnoverLayout } from "@/components/turnover/TurnoverLayout";
import { fmtMoney } from "@/components/turnover/turnoverFormat";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { useDeleteTurnoverProduct, useTurnoverProducts } from "@/hooks/useTurnover";
import { useTranslation } from "@/lib/i18n";
import type { TurnoverProduct } from "@/types";

export function TurnoverProductsPage() {
  const { t } = useTranslation();
  const { data: products, isLoading } = useTurnoverProducts();
  const deleteProduct = useDeleteTurnoverProduct();
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<TurnoverProduct | null>(null);

  function open(product: TurnoverProduct | null) {
    setEditing(product);
    setModalOpen(true);
  }

  function handleDelete(product: TurnoverProduct) {
    if (!window.confirm(t("turnover.product.confirmDelete", { name: product.name }))) return;
    deleteProduct.mutate(product.id, {
      onError: (err) => {
        if (err instanceof ApiError && err.status === 409) window.alert(t("turnover.product.deleteBlocked"));
      },
    });
  }

  return (
    <TurnoverLayout>
      <Card>
        <CardHeader>
          <CardTitle>{t("nav.turnoverProducts")}</CardTitle>
          <Button onClick={() => open(null)}>
            <Plus size={16} />
            {t("common.add")}
          </Button>
        </CardHeader>
        <CardContent>
          {isLoading ? (
            <p className="py-10 text-center text-sm text-text-muted">{t("common.loading")}</p>
          ) : (products ?? []).length === 0 ? (
            <p className="py-10 text-center text-sm text-text-muted">{t("turnover.product.empty")}</p>
          ) : (
            <ul className="divide-y divide-gridline">
              {(products ?? []).map((p) => (
                <li key={p.id} className="py-3">
                  <div className="flex items-start gap-3">
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-medium text-text-primary">{p.name}</p>
                      <p className="text-xs text-text-muted">
                        {t("turnover.product.nextCode", { code: p.next_unit_code })}
                        {p.planned_cost && p.planned_price
                          ? ` · ${t("turnover.product.plan", { cost: fmtMoney(p.planned_cost), price: fmtMoney(p.planned_price) })}`
                          : ""}
                      </p>
                    </div>
                    <span className="flex shrink-0 gap-1">
                      <button type="button" aria-label={t("common.edit")} onClick={() => open(p)} className="rounded-md p-1.5 text-text-muted hover:bg-surface-2 hover:text-text-primary">
                        <Pencil size={15} />
                      </button>
                      <button type="button" aria-label={t("common.delete")} onClick={() => handleDelete(p)} className="rounded-md p-1.5 text-text-muted hover:bg-surface-2 hover:text-danger">
                        <Trash2 size={15} />
                      </button>
                    </span>
                  </div>
                  <dl className="mt-2 grid grid-cols-3 gap-x-3 gap-y-1 text-xs sm:grid-cols-6">
                    <Stat label={t("turnover.product.bought")} value={String(p.bought)} />
                    <Stat label={t("turnover.product.inTransit")} value={String(p.in_transit)} />
                    <Stat label={t("turnover.product.inStock")} value={String(p.in_stock)} />
                    <Stat label={t("turnover.product.sold")} value={String(p.sold)} />
                    <Stat label={t("turnover.product.lost")} value={String(p.lost + p.returned)} />
                    <Stat label={t("turnover.product.stockValue")} value={fmtMoney(p.stock_value)} />
                    <Stat label={t("turnover.revenue")} value={fmtMoney(p.revenue)} />
                    <Stat
                      label={t("turnover.product.result")}
                      value={fmtMoney(p.profit)}
                      tone={Number(p.profit) < 0 ? "danger" : Number(p.profit) > 0 ? "success" : undefined}
                    />
                  </dl>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
      <ProductFormModal open={modalOpen} onClose={() => setModalOpen(false)} product={editing} />
    </TurnoverLayout>
  );
}

function Stat({ label, value, tone }: { label: string; value: string; tone?: "success" | "danger" }) {
  return (
    <div className="min-w-0">
      <dt className="truncate text-text-muted">{label}</dt>
      <dd className={`truncate font-medium tabular-nums ${tone === "danger" ? "text-danger" : tone === "success" ? "text-success" : "text-text-primary"}`}>
        {value}
      </dd>
    </div>
  );
}
