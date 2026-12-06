import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import * as turnoverApi from "@/api/turnover";
import { prepareImage } from "@/lib/imageResize";
import type {
  TurnoverProductInput,
  TurnoverPurchaseInput,
  TurnoverSaleInput,
  TurnoverSettingsInput,
} from "@/types";

// Every «Оборот» query lives under this prefix, so one invalidation
// refreshes all of them (stats depend on purchases, sales and settings).
const KEY = ["turnover"];

export const useTurnoverSettings = () =>
  useQuery({ queryKey: [...KEY, "settings"], queryFn: turnoverApi.fetchTurnoverSettings });
export const useTurnoverProducts = () =>
  useQuery({ queryKey: [...KEY, "products"], queryFn: turnoverApi.fetchTurnoverProducts });
export const useTurnoverPurchases = () =>
  useQuery({ queryKey: [...KEY, "purchases"], queryFn: turnoverApi.fetchTurnoverPurchases });
export const useTurnoverSales = () =>
  useQuery({ queryKey: [...KEY, "sales"], queryFn: turnoverApi.fetchTurnoverSales });
export const useTurnoverOverview = () =>
  useQuery({ queryKey: [...KEY, "overview"], queryFn: turnoverApi.fetchTurnoverOverview });
export const useTurnoverMonthly = () =>
  useQuery({ queryKey: [...KEY, "monthly"], queryFn: turnoverApi.fetchTurnoverMonthly });
export const useTurnoverForecast = () =>
  useQuery({ queryKey: [...KEY, "forecast"], queryFn: turnoverApi.fetchTurnoverForecast });

/** Purchases and sales create/update transactions on the business account,
 * which feed almost every other screen (accounts, transactions, dashboard,
 * budgets, reports…) — so a mutation that moves money refreshes every
 * query rather than keeping a list of keys that would drift. */
function useInvalidateAll(moneyMoved: boolean) {
  const queryClient = useQueryClient();
  return () => {
    if (moneyMoved) queryClient.invalidateQueries();
    else queryClient.invalidateQueries({ queryKey: KEY });
  };
}

export function useSaveTurnoverSettings() {
  const onSuccess = useInvalidateAll(true);
  return useMutation({ mutationFn: (input: TurnoverSettingsInput) => turnoverApi.updateTurnoverSettings(input), onSuccess });
}

export function useSaveTurnoverProduct() {
  const onSuccess = useInvalidateAll(false);
  return useMutation({
    mutationFn: ({ id, input }: { id: number | null; input: TurnoverProductInput }) =>
      id === null ? turnoverApi.createTurnoverProduct(input) : turnoverApi.updateTurnoverProduct(id, input),
    onSuccess,
  });
}

export function useDeleteTurnoverProduct() {
  const onSuccess = useInvalidateAll(false);
  return useMutation({ mutationFn: (id: number) => turnoverApi.deleteTurnoverProduct(id), onSuccess });
}

export function useSaveTurnoverPurchase() {
  const onSuccess = useInvalidateAll(true);
  return useMutation({
    mutationFn: ({ id, input }: { id: number | null; input: TurnoverPurchaseInput }) =>
      id === null ? turnoverApi.createTurnoverPurchase(input) : turnoverApi.updateTurnoverPurchase(id, input),
    onSuccess,
  });
}

export function useDeleteTurnoverPurchase() {
  const onSuccess = useInvalidateAll(true);
  return useMutation({ mutationFn: (id: number) => turnoverApi.deleteTurnoverPurchase(id), onSuccess });
}

export function useSaveTurnoverSale() {
  const onSuccess = useInvalidateAll(true);
  return useMutation({
    mutationFn: ({ id, input }: { id: number | null; input: TurnoverSaleInput }) =>
      id === null ? turnoverApi.createTurnoverSale(input) : turnoverApi.updateTurnoverSale(id, input),
    onSuccess,
  });
}

export function useDeleteTurnoverSale() {
  const onSuccess = useInvalidateAll(true);
  return useMutation({ mutationFn: (id: number) => turnoverApi.deleteTurnoverSale(id), onSuccess });
}

/** One unit photo as a Blob. Kept outside the «Оборот» prefix: a photo never
 * changes once uploaded, so refreshing the lists must not re-download it. */
export const useTurnoverPhoto = (id: number) =>
  useQuery({
    queryKey: ["turnover-photo", id],
    queryFn: () => turnoverApi.fetchTurnoverPhoto(id),
    staleTime: Infinity,
  });

/** Shrinks each picked image on the device, then uploads them one by one. */
export function useAddTurnoverPhotos() {
  const onSuccess = useInvalidateAll(false);
  return useMutation({
    mutationFn: async ({ purchaseId, files }: { purchaseId: number; files: File[] }) => {
      for (const file of files) {
        await turnoverApi.addTurnoverPhoto(purchaseId, await prepareImage(file));
      }
    },
    // Refresh even after a partial failure, so the photos that did upload show.
    onSettled: onSuccess,
  });
}

export function useDeleteTurnoverPhoto() {
  const onSuccess = useInvalidateAll(false);
  return useMutation({ mutationFn: (id: number) => turnoverApi.deleteTurnoverPhoto(id), onSuccess });
}
