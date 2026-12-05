import { Badge } from "@/components/ui/Badge";
import { useTranslation, type TranslationKey } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import type { PurchaseStatus } from "@/types";
import { purchaseGroup } from "@/components/turnover/turnoverFormat";

const GROUP_CLASSES = {
  ordered: "bg-surface-2 text-text-secondary",
  transit: "bg-[#2a78d6]/15 text-[#2a78d6]",
  stock: "bg-[#1baf7a]/15 text-[#1baf7a]",
  sold: "bg-success/15 text-success",
  writeoff: "bg-danger/15 text-danger",
} as const;

export function PurchaseStatusBadge({ status }: { status: PurchaseStatus }) {
  const { t } = useTranslation();
  return (
    <Badge className={cn("shrink-0", GROUP_CLASSES[purchaseGroup(status)])}>
      {t(`turnover.status.${status}` as TranslationKey)}
    </Badge>
  );
}
