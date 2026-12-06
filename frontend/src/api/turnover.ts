import { api } from "@/api/client";
import type {
  TurnoverForecastScenario,
  TurnoverMonthRow,
  TurnoverPhotoInput,
  TurnoverOverview,
  TurnoverProduct,
  TurnoverProductInput,
  TurnoverPurchase,
  TurnoverPurchaseInput,
  TurnoverSale,
  TurnoverSaleInput,
  TurnoverSettings,
  TurnoverSettingsInput,
} from "@/types";

export const fetchTurnoverSettings = () => api.get<TurnoverSettings>("/turnover/settings");
export const updateTurnoverSettings = (input: TurnoverSettingsInput) =>
  api.put<TurnoverSettings>("/turnover/settings", input);

export const fetchTurnoverProducts = () => api.get<TurnoverProduct[]>("/turnover/products");
export const createTurnoverProduct = (input: TurnoverProductInput) =>
  api.post<TurnoverProduct>("/turnover/products", input);
export const updateTurnoverProduct = (id: number, input: Partial<TurnoverProductInput>) =>
  api.patch<TurnoverProduct>(`/turnover/products/${id}`, input);
export const deleteTurnoverProduct = (id: number) => api.delete<void>(`/turnover/products/${id}`);

export const fetchTurnoverPurchases = () => api.get<TurnoverPurchase[]>("/turnover/purchases");
export const createTurnoverPurchase = (input: TurnoverPurchaseInput) =>
  api.post<TurnoverPurchase>("/turnover/purchases", input);
export const updateTurnoverPurchase = (id: number, input: Partial<TurnoverPurchaseInput>) =>
  api.patch<TurnoverPurchase>(`/turnover/purchases/${id}`, input);
export const deleteTurnoverPurchase = (id: number) => api.delete<void>(`/turnover/purchases/${id}`);

export const fetchTurnoverSales = () => api.get<TurnoverSale[]>("/turnover/sales");
export const createTurnoverSale = (input: TurnoverSaleInput) => api.post<TurnoverSale>("/turnover/sales", input);
export const updateTurnoverSale = (id: number, input: Partial<TurnoverSaleInput>) =>
  api.patch<TurnoverSale>(`/turnover/sales/${id}`, input);
export const deleteTurnoverSale = (id: number) => api.delete<void>(`/turnover/sales/${id}`);

/** Stats are computed "as of today" — the user's today, not the server's:
 * the server runs in UTC, so around midnight (and in the first hours of a
 * month) its date would put «этот месяц» in the wrong month. */
function asOfToday(): string {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

export const fetchTurnoverOverview = () => api.get<TurnoverOverview>(`/turnover/overview?as_of=${asOfToday()}`);
export const fetchTurnoverMonthly = () => api.get<TurnoverMonthRow[]>(`/turnover/monthly?as_of=${asOfToday()}`);
export const fetchTurnoverForecast = () => api.get<TurnoverForecastScenario[]>(`/turnover/forecast?as_of=${asOfToday()}`);

// Photos of a purchased unit. Images need the auth header, so they are
// downloaded as blobs rather than linked by URL.
export const addTurnoverPhoto = (purchaseId: number, input: TurnoverPhotoInput) =>
  api.post<{ id: number; purchase_id: number }>(`/turnover/purchases/${purchaseId}/photos`, input);
export const fetchTurnoverPhoto = (id: number) => api.getBlob(`/turnover/photos/${id}`);
export const deleteTurnoverPhoto = (id: number) => api.delete<void>(`/turnover/photos/${id}`);
