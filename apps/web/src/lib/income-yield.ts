/**
 * Proventos: o rendimento da carteira e o ano contra o ano anterior (plano 2026-12-11,
 * 8.3). Dinheiro em centavos (`decimal.ts`).
 */
import { percentOf, subtractMoney, sumMoney, toCents } from "./decimal";
import type { CurrencyCode } from "./format";

/**
 * Proventos de 12 meses só dos ativos que a carteira tem hoje, pelas cotas de hoje: o que veio
 * de um ativo já vendido, ou de menos cotas do que agora, não diz quanto a carteira de hoje rende.
 */
export function heldIncome(
  tickers: { ticker: string; current_12_months: string }[],
  held: Iterable<string>,
): string {
  const keep = new Set(held);
  return sumMoney(tickers.filter((t) => keep.has(t.ticker)).map((t) => t.current_12_months));
}

/** Yield on cost da carteira: proventos dos ativos de hoje ÷ o custo deles (`"6.00"` = 6%). */
export function portfolioYieldOnCost(income: string, totalCost: string): string | null {
  if (toCents(totalCost) <= BigInt(0)) return null;
  return percentOf(income, totalCost, 2);
}

/**
 * Dividend yield da carteira: proventos de 12 meses dos ativos de hoje ÷ valor de mercado de hoje
 * (`"6.00"` = 6%). Sem cotação de algum ativo, não há percentual: o custo no lugar do preço
 * daria um número errado.
 */
export function portfolioYield(
  last12Months: string,
  summary: { market_value: string | null; positions_without_quote: number } | undefined,
): string | null {
  if (!summary || summary.market_value === null || summary.positions_without_quote > 0) {
    return null;
  }
  if (toCents(summary.market_value) <= BigInt(0)) return null;
  return percentOf(last12Months, summary.market_value, 2);
}

export type YearChange = {
  total: string;
  /** % contra o ano anterior (`null` sem provento nele). */
  change: string | null;
  /** No ano de hoje, o último mês fechado (a comparação usa os mesmos meses). */
  through: number | null;
};

/**
 * Total de cada ano e a variação contra o anterior. O ano de hoje vai até o último mês
 * fechado: o mês em curso ainda vai receber e perderia sempre para o mês cheio do ano
 * passado. Em janeiro não há mês fechado, então não há comparação.
 */
export function yearOverYear(
  months: { month: string; amount: string }[],
  today: string,
): Map<string, YearChange> {
  const current = today.slice(0, 4);
  const closed = Number(today.slice(5, 7)) - 1;
  const total = (year: string, upTo = 12) =>
    sumMoney(
      months
        .filter((m) => m.month.startsWith(`${year}-`) && Number(m.month.slice(5, 7)) <= upTo)
        .map((m) => m.amount),
    );
  const years = [...new Set(months.map((m) => m.month.slice(0, 4)))].filter(
    (year) => year <= current,
  );
  const result = new Map<string, YearChange>();
  for (const year of years) {
    const upTo = year === current ? closed : 12;
    const mine = total(year, upTo);
    const before = total(String(Number(year) - 1), upTo);
    result.set(year, {
      total: mine,
      change:
        toCents(before) === BigInt(0) ? null : percentOf(subtractMoney(mine, before), before, 2),
      through: year === current ? closed : null,
    });
  }
  return result;
}

/** O que ainda vai cair, por ano de pagamento: a série mensal soma isso junto com o recebido. */
export function upcomingByYear(
  events: { pay_date: string; amount: string }[],
  today: string,
): Map<string, string> {
  const result = new Map<string, string>();
  for (const event of events) {
    if (event.pay_date <= today) continue;
    const year = event.pay_date.slice(0, 4);
    result.set(year, sumMoney([result.get(year) ?? "0.00", event.amount]));
  }
  return result;
}

/** As moedas da tela de Proventos: as que já têm provento e as dos ativos de hoje. Só com as
 * primeiras, quem tem ativos em dólar sem nenhum provento gravado não via o dólar. */
export function incomeCurrencies(
  summary: readonly { currency: CurrencyCode }[],
  positions: readonly { currency: CurrencyCode }[],
): CurrencyCode[] {
  return [...new Set([...summary, ...positions].map((item) => item.currency))].sort();
}
