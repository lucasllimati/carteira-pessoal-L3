/** Gráfico com indicadores e alertas de preço (ADR 0062). */
import type { CurrencyCode } from "../format";
import { jsonRequest, request } from "./client";

export type TechnicalDays = 30 | 90 | 180 | 365 | 1095;

export type TechnicalPoint = {
  date: string;
  close: string;
  /** Médias de 20, 50 e 200 pregões; nulas enquanto não há pregões suficientes. */
  average_20: string | null;
  average_50: string | null;
  average_200: string | null;
  /** Bandas de Bollinger. */
  lower: string | null;
  upper: string | null;
  /** IFR de 14 pregões, de 0 a 100. */
  rsi: string | null;
};

export type PriceChart = {
  ticker: string;
  currency: CurrencyCode;
  /** O gráfico recomeçou neste pregão: salto de 30% ou mais (possível desdobramento). */
  restarted_on: string | null;
  points: TechnicalPoint[];
  trades: { date: string; side: "buy" | "sell"; price: string }[];
};

export const getPriceChart = (ticker: string, currency: CurrencyCode, days: TechnicalDays) =>
  request<PriceChart>(
    `/portfolio/price-chart?ticker=${encodeURIComponent(ticker)}&currency=${currency}&days=${days}&quotes=true`,
  );

export type Mood = "extreme_fear" | "fear" | "neutral" | "greed" | "extreme_greed";
/** Medo e ganância em cripto, de 0 a 100, um por dia (ADR 0064). */
export type MoodDay = { date: string; value: number; mood: Mood };
export const getCryptoMood = () => request<MoodDay[]>("/market/crypto-mood?quotes=true");

export type AlertDirection = "up" | "down";
export type PriceAlert = {
  id: string;
  ticker: string;
  currency: CurrencyCode;
  direction: AlertDirection;
  price: string;
  price_now: string | null;
  /** O primeiro dia em que o preço chegou; nulo = ainda não (ou cotações desligadas). */
  reached_on: string | null;
};

export const getPriceAlerts = (quotes: boolean) =>
  request<PriceAlert[]>(`/portfolio/price-alerts${quotes ? "?quotes=true" : ""}`);
export const addPriceAlert = (body: {
  ticker: string;
  currency: CurrencyCode;
  direction: AlertDirection;
  price: string;
}) => jsonRequest<void>("/portfolio/price-alerts", "POST", body);
export const deletePriceAlert = (id: string) =>
  jsonRequest<void>(`/portfolio/price-alerts/${encodeURIComponent(id)}`, "DELETE");
