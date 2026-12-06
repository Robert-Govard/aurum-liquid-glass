import { useEffect, useState } from "react";
import { ApiError } from "@/api/client";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { Input, Label } from "@/components/ui/Input";
import { Switch } from "@/components/ui/Switch";
import { toNullable } from "@/components/turnover/turnoverFormat";
import { useSaveTurnoverProduct } from "@/hooks/useTurnover";
import { useTranslation } from "@/lib/i18n";
import type { TurnoverProduct } from "@/types";

interface Props {
  open: boolean;
  onClose: () => void;
  product: TurnoverProduct | null;
}

const EMPTY = { name: "", code_prefix: "", planned_cost: "", planned_price: "" };

export function ProductFormModal({ open, onClose, product }: Props) {
  const { t } = useTranslation();
  const save = useSaveTurnoverProduct();
  const [form, setForm] = useState(EMPTY);
  const [isClothing, setIsClothing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setForm(
      product
        ? {
            name: product.name,
            code_prefix: product.code_prefix,
            planned_cost: product.planned_cost ?? "",
            planned_price: product.planned_price ?? "",
          }
        : EMPTY
    );
    setIsClothing(product?.is_clothing ?? false);
    setError(null);
  }, [open, product]);

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      await save.mutateAsync({
        id: product?.id ?? null,
        input: {
          name: form.name.trim(),
          code_prefix: form.code_prefix.trim(),
          planned_cost: toNullable(form.planned_cost),
          planned_price: toNullable(form.planned_price),
          is_clothing: isClothing,
        },
      });
      onClose();
    } catch (err) {
      setError(err instanceof ApiError && err.status === 409 ? t("turnover.product.prefixTaken") : t("turnover.saveError"));
    }
  }

  const set = (key: keyof typeof EMPTY) => (event: React.ChangeEvent<HTMLInputElement>) =>
    setForm((prev) => ({ ...prev, [key]: event.target.value }));

  return (
    <Dialog open={open} onClose={onClose} title={product ? t("turnover.product.editTitle") : t("turnover.product.newTitle")}>
      <form onSubmit={handleSubmit} className="space-y-3">
        <div>
          <Label htmlFor="tp-name">{t("turnover.product.name")}</Label>
          <Input id="tp-name" required value={form.name} onChange={set("name")} />
        </div>
        <div>
          <Label htmlFor="tp-prefix">{t("turnover.product.prefix")}</Label>
          <Input id="tp-prefix" required value={form.code_prefix} onChange={set("code_prefix")} placeholder="ABC" />
          <p className="mt-1 text-xs text-text-muted">{t("turnover.product.prefixHint")}</p>
        </div>
        <div className="grid grid-cols-2 gap-3">
          <div>
            <Label htmlFor="tp-cost">{t("turnover.product.plannedCost")}</Label>
            <Input id="tp-cost" type="number" min="0" step="0.01" inputMode="decimal" value={form.planned_cost} onChange={set("planned_cost")} />
          </div>
          <div>
            <Label htmlFor="tp-price">{t("turnover.product.plannedPrice")}</Label>
            <Input id="tp-price" type="number" min="0" step="0.01" inputMode="decimal" value={form.planned_price} onChange={set("planned_price")} />
          </div>
        </div>
        <div className="flex items-start justify-between gap-3 rounded-lg bg-surface-2 p-3">
          <div className="min-w-0">
            <p className="text-sm font-medium text-text-primary">{t("turnover.product.isClothing")}</p>
            <p className="text-xs text-text-muted">{t("turnover.product.isClothingHint")}</p>
          </div>
          <Switch checked={isClothing} onChange={setIsClothing} aria-label={t("turnover.product.isClothing")} />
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
    </Dialog>
  );
}
