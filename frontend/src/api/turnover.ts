import { api } from "@/api/client";
import type {
  TurnoverForecastScenario,
  TurnoverMonthRow,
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

export const fetchTurnoverOverview = () => api.get<TurnoverOverview>("/turnover/overview");
export const fetchTurnoverMonthly = () => api.get<TurnoverMonthRow[]>("/turnover/monthly");
export const fetchTurnoverForecast = () => api.get<TurnoverForecastScenario[]>("/turnover/forecast");
