import { useEffect, useRef, useState } from "react";
import { ChevronLeft, ChevronRight, ExternalLink, ImagePlus, ImageOff, Pencil, Trash2 } from "lucide-react";
import { ApiError } from "@/api/client";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { PurchaseStatusBadge } from "@/components/turnover/PurchaseStatusBadge";
import { useAddTurnoverPhotos, useDeleteTurnoverPhoto, useTurnoverPhoto } from "@/hooks/useTurnover";
import { useTranslation } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import { isWebUrl, linkLabel } from "@/lib/webUrl";
import type { TurnoverPurchase } from "@/types";

/** Same cap as the server (turnover_photo_service.MAX_PHOTOS_PER_UNIT). */
const MAX_PHOTOS = 10;

/** Object URL for one stored photo, released when the photo leaves the screen. */
function usePhotoUrl(id: number): string | null {
  const { data } = useTurnoverPhoto(id);
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    if (!data) return;
    const objectUrl = URL.createObjectURL(data);
    setUrl(objectUrl);
    return () => URL.revokeObjectURL(objectUrl);
  }, [data]);
  return url;
}

function Photo({ id, alt, className }: { id: number; alt: string; className?: string }) {
  const url = usePhotoUrl(id);
  return url ? (
    <img src={url} alt={alt} className={className} />
  ) : (
    <span className={cn("block animate-pulse bg-surface-2", className)} />
  );
}

interface Props {
  /** The unit to show; the dialog is closed while null. */
  purchase: TurnoverPurchase | null;
  onClose: () => void;
  onEdit: (purchase: TurnoverPurchase) => void;
}

/** Unit card: photos, name, quantity, supplier, size (clothing only) and comment. */
export function PurchaseDetailsModal({ purchase, onClose, onEdit }: Props) {
  const { t } = useTranslation();
  const addPhotos = useAddTurnoverPhotos();
  const deletePhoto = useDeleteTurnoverPhoto();
  const fileInput = useRef<HTMLInputElement>(null);
  const [index, setIndex] = useState(0);
  const [error, setError] = useState<string | null>(null);

  const photoIds = purchase?.photo_ids ?? [];
  const current = Math.min(index, Math.max(0, photoIds.length - 1));
  const freeSlots = MAX_PHOTOS - photoIds.length;

  useEffect(() => {
    setIndex(0);
    setError(null);
  }, [purchase?.id]);

  async function handleFiles(event: React.ChangeEvent<HTMLInputElement>) {
    const files = Array.from(event.target.files ?? []);
    event.target.value = "";
    if (!purchase || files.length === 0) return;
    setError(files.length > freeSlots ? t("turnover.details.photoLimit", { max: MAX_PHOTOS }) : null);
    try {
      await addPhotos.mutateAsync({ purchaseId: purchase.id, files: files.slice(0, freeSlots) });
      // Show the first of the new photos.
      setIndex(photoIds.length);
    } catch (err) {
      setError(
        err instanceof ApiError && err.status === 409
          ? t("turnover.details.photoLimit", { max: MAX_PHOTOS })
          : t("turnover.details.uploadError")
      );
    }
  }

  function handleDeletePhoto() {
    const id = photoIds[current];
    if (id !== undefined && window.confirm(t("turnover.details.confirmDeletePhoto"))) {
      deletePhoto.mutate(id, { onSuccess: () => setIndex(Math.max(0, current - 1)) });
    }
  }

  const step = (delta: number) => setIndex((current + delta + photoIds.length) % photoIds.length);

  return (
    <Dialog open={purchase !== null} onClose={onClose} title={purchase?.product_name ?? ""}>
      {purchase && (
        <div className="space-y-4">
          <div className="flex items-center gap-2">
            <span className="text-sm text-text-muted">{purchase.unit_code}</span>
            <PurchaseStatusBadge status={purchase.status} />
          </div>

          {photoIds.length > 0 ? (
            <div className="space-y-2">
              <div className="relative overflow-hidden rounded-xl bg-surface-2">
                <Photo
                  key={photoIds[current]}
                  id={photoIds[current]}
                  alt={purchase.product_name}
                  className="aspect-square max-h-[55vh] w-full object-contain"
                />
                {photoIds.length > 1 && (
                  <>
                    <button
                      type="button"
                      aria-label={t("turnover.details.prev")}
                      onClick={() => step(-1)}
                      className="absolute left-2 top-1/2 -translate-y-1/2 rounded-full bg-black/40 p-1.5 text-white"
                    >
                      <ChevronLeft size={18} />
                    </button>
                    <button
                      type="button"
                      aria-label={t("turnover.details.next")}
                      onClick={() => step(1)}
                      className="absolute right-2 top-1/2 -translate-y-1/2 rounded-full bg-black/40 p-1.5 text-white"
                    >
                      <ChevronRight size={18} />
                    </button>
                    <span className="absolute bottom-2 left-1/2 -translate-x-1/2 rounded-full bg-black/40 px-2 py-0.5 text-xs tabular-nums text-white">
                      {current + 1} / {photoIds.length}
                    </span>
                  </>
                )}
                <button
                  type="button"
                  aria-label={t("turnover.details.deletePhoto")}
                  onClick={handleDeletePhoto}
                  disabled={deletePhoto.isPending}
                  className="absolute right-2 top-2 rounded-full bg-black/40 p-1.5 text-white hover:bg-danger"
                >
                  <Trash2 size={15} />
                </button>
              </div>
              {photoIds.length > 1 && (
                <div className="flex gap-2 overflow-x-auto pb-1">
                  {photoIds.map((id, i) => (
                    <button
                      key={id}
                      type="button"
                      onClick={() => setIndex(i)}
                      className={cn(
                        "h-14 w-14 shrink-0 overflow-hidden rounded-lg border-2",
                        i === current ? "border-text-primary" : "border-transparent opacity-70"
                      )}
                    >
                      <Photo id={id} alt="" className="h-full w-full object-cover" />
                    </button>
                  ))}
                </div>
              )}
            </div>
          ) : (
            <div className="flex aspect-[4/3] w-full flex-col items-center justify-center gap-2 rounded-xl bg-surface-2 text-text-muted">
              <ImageOff size={28} />
              <span className="text-sm">{t("turnover.details.noPhotos")}</span>
            </div>
          )}

          <input ref={fileInput} type="file" accept="image/*" multiple className="hidden" onChange={handleFiles} />
          <Button
            type="button"
            variant="ghost"
            className="w-full"
            disabled={addPhotos.isPending || freeSlots <= 0}
            onClick={() => fileInput.current?.click()}
          >
            <ImagePlus size={16} />
            {addPhotos.isPending
              ? t("turnover.details.uploading")
              : freeSlots <= 0
                ? t("turnover.details.photoLimit", { max: MAX_PHOTOS })
                : t("turnover.details.addPhoto")}
          </Button>
          {error && <p className="text-sm text-danger">{error}</p>}

          <dl className="divide-y divide-gridline rounded-lg border border-border text-sm">
            <div className="flex gap-3 px-3 py-2">
              <dt className="w-28 shrink-0 text-text-muted">{t("turnover.details.name")}</dt>
              <dd className="min-w-0 break-words text-text-primary">{purchase.product_name}</dd>
            </div>
            <div className="flex gap-3 px-3 py-2">
              <dt className="w-28 shrink-0 text-text-muted">{t("turnover.purchase.quantity")}</dt>
              <dd className="min-w-0 text-text-primary">{t("turnover.details.pieces", { count: purchase.quantity })}</dd>
            </div>
            {(purchase.seller || isWebUrl(purchase.supplier_url)) && (
              <div className="flex items-center gap-3 px-3 py-2">
                <dt className="w-28 shrink-0 text-text-muted">{t("turnover.details.supplier")}</dt>
                <dd className="flex min-w-0 flex-wrap items-center gap-2 text-text-primary">
                  {purchase.seller && <span className="break-words">{purchase.seller}</span>}
                  {/* Only http(s) links reach here (checked on save and again
                      now); the full address shows on hover, the chip shows the site. */}
                  {isWebUrl(purchase.supplier_url) && (
                    <a
                      href={purchase.supplier_url}
                      target="_blank"
                      rel="noopener noreferrer nofollow"
                      title={purchase.supplier_url}
                      className="inline-flex max-w-full items-center gap-1 rounded-full bg-surface-2 px-2.5 py-1 text-xs font-medium text-text-primary hover:bg-gridline"
                    >
                      <span className="truncate">{linkLabel(purchase.supplier_url)}</span>
                      <ExternalLink size={12} className="shrink-0 text-text-muted" aria-hidden />
                    </a>
                  )}
                </dd>
              </div>
            )}
            {purchase.product_is_clothing && (
              <div className="flex gap-3 px-3 py-2">
                <dt className="w-28 shrink-0 text-text-muted">{t("turnover.purchase.size")}</dt>
                <dd className="min-w-0 break-words text-text-primary">{purchase.size || "—"}</dd>
              </div>
            )}
            <div className="flex gap-3 px-3 py-2">
              <dt className="w-28 shrink-0 text-text-muted">{t("turnover.purchase.comment")}</dt>
              <dd className="min-w-0 whitespace-pre-wrap break-words text-text-primary">{purchase.notes || "—"}</dd>
            </div>
          </dl>

          <div className="flex justify-end gap-2">
            <Button type="button" variant="ghost" onClick={onClose}>
              {t("common.close")}
            </Button>
            <Button type="button" onClick={() => onEdit(purchase)}>
              <Pencil size={15} />
              {t("common.edit")}
            </Button>
          </div>
        </div>
      )}
    </Dialog>
  );
}
