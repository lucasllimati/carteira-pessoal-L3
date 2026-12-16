/**
 * O que uma compra ou venda salva mudou dali para frente. Posições, aportes, Visão geral,
 * Patrimônio e Fechamento saem sempre das compras e vendas; dos proventos, só os lançados
 * por cota acompanham a quantidade (ADR 0023).
 */
import type { IncomeEventItem, TradeInput, TradeItem } from "./api";
import { count } from "./plural";

export type TradeChange = { tickers: string[]; since: string };

/** O ativo e a data mais antiga tocados (na edição, contam o antes e o depois). */
export function tradeChange(before: TradeItem | null, after: TradeInput): TradeChange {
  const tickers = new Set([after.ticker, ...(before ? [before.ticker] : [])]);
  const since =
    before && before.trade_date < after.trade_date ? before.trade_date : after.trade_date;
  return { tickers: [...tickers], since };
}

/** Proventos do ativo dali para frente: os refeitos (por cota) e os de total fixo. */
export function incomeAfter(change: TradeChange, events: IncomeEventItem[]) {
  const touched = events.filter(
    (e) => change.tickers.includes(e.ticker) && (e.ex_date ?? e.pay_date) >= change.since,
  );
  const rescaled = touched.filter((e) => e.per_share !== null).length;
  return { rescaled, fixed: touched.length - rescaled };
}

export function incomeText({ rescaled, fixed }: { rescaled: number; fixed: number }): string {
  if (rescaled + fixed === 0) return "Nenhum provento deste ativo lançado depois dessa data.";
  const parts: string[] = [];
  if (rescaled > 0) {
    parts.push(
      `${count(rescaled, "provento por cota acompanha", "proventos por cota acompanham")} a quantidade nova.`,
    );
  }
  if (fixed > 0) {
    parts.push(
      `${count(fixed, "provento com total fixo ficou como estava", "proventos com total fixo ficaram como estavam")}: confira.`,
    );
  }
  return parts.join(" ");
}

const DECIMAL = /^(\d+)(?:\.(\d+))?$/;

/** Quantidade × preço (strings decimais da API), em centavos, para mostrar antes de salvar. */
export function tradeTotal(quantity: string, price: string): string | null {
  const a = DECIMAL.exec(quantity);
  const b = DECIMAL.exec(price);
  if (!a || !b) return null;
  const places = (a[2] ?? "").length + (b[2] ?? "").length;
  const product = BigInt(a[1] + (a[2] ?? "")) * BigInt(b[1] + (b[2] ?? ""));
  const scale = BigInt(10) ** BigInt(places);
  const cents = (product * BigInt(200) + scale) / (scale * BigInt(2));
  const text = cents.toString().padStart(3, "0");
  return `${text.slice(0, -2)}.${text.slice(-2)}`;
}
