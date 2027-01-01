/** Inflação dos preços: IPCA por grupo, o peso dos gastos da pessoa e a cesta dela (ADR 0061). */
import { jsonRequest, request } from "./client";

export type PriceGroup =
  | "food"
  | "housing"
  | "household"
  | "clothing"
  | "transport"
  | "health"
  | "personal"
  | "education"
  | "communication"
  | "general";

export type GroupPrices = {
  group: PriceGroup;
  month_pct: string;
  /** Acumulado em 12 meses. */
  year_pct: string;
  /** % no orçamento da família média do IBGE. */
  weight: string;
  /** % do gasto da pessoa; nulo = sem gasto no grupo. */
  own_share: string | null;
  categories: string[];
};

export type Prices = {
  month: string;
  month_pct: string;
  year_pct: string;
  own_pct: string | null;
  /** Meses com gasto, de 12, que deram o peso. */
  own_months: number;
  groups: GroupPrices[];
};

/** `null` = o IBGE não respondeu ou os índices estão desligados. */
export const getPrices = () => request<Prices | null>("/finance/prices");

export type BasketPrice = { id: string; on_date: string; price: string };
export type BasketItem = { name: string; quantity: string; prices: BasketPrice[] };
export type Basket = {
  items: BasketItem[];
  /** Um por mês; `index` é 100 no primeiro. */
  points: { month: string; index: string; cost: string }[];
};

export const getBasket = () => request<Basket>("/finance/basket");
export const saveBasketPrice = (body: {
  item: string;
  on_date: string;
  price: string;
  quantity: string;
}) => jsonRequest<void>("/finance/basket", "PUT", body);
export const deleteBasketPrice = (id: string) =>
  jsonRequest<void>(`/finance/basket/${encodeURIComponent(id)}`, "DELETE");
