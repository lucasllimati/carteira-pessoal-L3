/**
 * Os indicadores de um ativo e a colocação dele num grupo (tela Comparar, tela do ativo): do
 * Yahoo (preço, proventos, oscilação) e da CVM (P/L, P/VP, lucro, vacância). São números para
 * comparar, não uma nota: "1º" é só o maior ou o menor daquela linha.
 */
import * as api from "./api";
import type { AssetClass, CompanyReport, CorporateEventItem, FundReport, SideAsset } from "./api";
import { changeAfter, multiplesOf } from "./company-report";
import { formatPercent, formatShare, toChartNumber } from "./format";
import { formatPriceToBook, priceToBook } from "./fund-report";
import { underwater } from "./risk";
import { whenFree } from "./when-free";

export type IndicatorKey =
  "total" | "price" | "yield" | "earnings" | "book" | "equity" | "vacancy" | "volatility" | "drop";

export type Indicator = {
  key: IndicatorKey;
  label: string;
  hint: string;
  /** Quem fica em 1º: o maior ou o menor número. */
  first: "high" | "low";
  text: (value: number) => string;
};

const signed = (value: number) => formatPercent(value.toFixed(2));
const share = (value: number) => formatShare(value.toFixed(2));

export const INDICATORS: Indicator[] = [
  {
    key: "total",
    label: "Rentabilidade com proventos",
    hint: "Preço e proventos reinvestidos no período",
    first: "high",
    text: signed,
  },
  {
    key: "price",
    label: "Só o preço",
    hint: "Quanto o preço variou no período",
    first: "high",
    text: signed,
  },
  {
    key: "yield",
    label: "Proventos em 12 meses",
    hint: "Tudo que pagou por ação ou cota, sobre o último preço",
    first: "high",
    text: share,
  },
  {
    key: "earnings",
    label: "P/L",
    hint: "Anos do lucro atual que o preço paga; em 1º, o menor",
    first: "low",
    text: formatPriceToBook,
  },
  {
    key: "book",
    label: "P/VP",
    hint: "Preço dividido pelo patrimônio por ação ou cota; em 1º, o menor",
    first: "low",
    text: formatPriceToBook,
  },
  {
    key: "equity",
    label: "Lucro ÷ patrimônio (ROE)",
    hint: "Quanto a empresa lucra sobre o que é dos sócios",
    first: "high",
    text: share,
  },
  {
    key: "vacancy",
    label: "Área vazia (vacância)",
    hint: "Dos imóveis prontos para renda; em 1º, a menor",
    first: "low",
    text: share,
  },
  {
    key: "volatility",
    label: "Oscilação em um ano",
    hint: "Quanto o preço balança; em 1º, o que balança menos",
    first: "low",
    text: share,
  },
  {
    key: "drop",
    label: "Maior queda no período",
    hint: "Do ponto mais alto ao mais baixo; em 1º, a menor",
    first: "high",
    text: signed,
  },
];

export type Facts = {
  code: string;
  /** `null`: o Yahoo não respondeu por ele. */
  side: SideAsset | null;
  values: Record<IndicatorKey, number | null>;
};

const numberOf = (value: string | null | undefined) =>
  value == null ? null : toChartNumber(value);

export function factsOf(
  code: string,
  side: SideAsset | null,
  company: CompanyReport | null,
  fund: FundReport | null,
  events: readonly CorporateEventItem[] = [],
): Facts {
  const price = side?.last_close ?? null;
  const multiples = company && multiplesOf(price, company, changeAfter(events, company));
  const drops = underwater(side?.values ?? []).filter((v): v is number => v !== null);
  return {
    code,
    side: side?.last_close == null ? null : side,
    values: {
      total: numberOf(side?.total),
      price: numberOf(side?.price_total),
      yield: numberOf(side?.yield_pct),
      earnings: multiples?.priceToEarnings ?? null,
      book: fund ? priceToBook(price, fund.book_value) : (multiples?.priceToBook ?? null),
      equity: multiples?.returnOnEquity ?? null,
      vacancy: fund?.vacancy && !fund.vacancy.doubtful ? numberOf(fund.vacancy.percent) : null,
      volatility: numberOf(side?.volatility_pct),
      drop: drops.length > 1 ? Math.min(...drops) : null,
    },
  };
}

/** Quem tem o número, do 1º ao último; empate (no que a tela escreve) divide o lugar. */
export function placesOf(
  facts: readonly Facts[],
  { key, first, text }: Indicator,
): { code: string; value: number; place: number }[] {
  const known = facts
    .flatMap(({ code, values }) => {
      const value = values[key];
      return value === null ? [] : [{ code, value }];
    })
    .sort((a, b) => (first === "high" ? b.value - a.value : a.value - b.value));
  return known.map((row) => ({
    ...row,
    place: known.findIndex((other) => text(other.value) === text(row.value)) + 1,
  }));
}

/** Só as linhas em que alguém tem número. */
export const usedIndicators = (facts: readonly Facts[]) =>
  INDICATORS.filter(({ key }) => facts.some((f) => f.values[key] !== null));

const BATCH = 10;
const LISTED = /^[A-Z][A-Z0-9]{3}(?:[3-8]|11)$/;

/** Uma fonte fora do ar tira só os números dela; a sessão vencida segue para a moldura. */
const orNull = <T>(read: Promise<T>): Promise<T | null> =>
  read.catch((error: unknown) => {
    if (error instanceof api.UnauthorizedError) throw error;
    return null;
  });

export type LoadedFacts = { days: string[]; facts: Facts[]; missing: string[] };

/** Tudo de cada código, em lotes; `missing` diz qual fonte não respondeu. */
export async function loadFacts(
  codes: string[],
  { currency = "BRL", years = 1 }: { currency?: "BRL" | "USD"; years?: number } = {},
): Promise<LoadedFacts> {
  if (codes.length === 0) return { days: [], facts: [], missing: [] };
  const listed = codes.filter((code) => LISTED.test(code));
  const elevens = listed.filter((code) => code.endsWith("11"));
  const sides = async () => {
    const found: api.SideBySide[] = [];
    // Um lote por vez: o servidor monta uma comparação por pessoa.
    for (let from = 0; from < codes.length; from += BATCH) {
      const batch = codes.slice(from, from + BATCH);
      found.push(await whenFree(() => api.getSideBySide(batch, currency, years)));
    }
    return found;
  };
  const [prices, companies, funds, events] = await Promise.all([
    sides(),
    listed.length > 0 ? orNull(api.getCompanyReports(listed)) : { items: [] },
    elevens.length > 0 ? orNull(api.getFundReports(elevens)) : { items: [] },
    orNull(api.listCorporateEvents()),
  ]);
  const items = prices.flatMap((p) => p.items);
  return {
    days: prices[0].days,
    facts: codes.map((code) =>
      factsOf(
        code,
        items.find((i) => i.code === code) ?? null,
        companies?.items.find((c) => c.ticker === code) ?? null,
        funds?.items.find((f) => f.ticker === code) ?? null,
        events ?? [],
      ),
    ),
    missing: [
      ...(companies === null ? ["balanços das empresas"] : []),
      ...(funds === null ? ["informes dos fundos"] : []),
    ],
  };
}

/** De acordo com o tipo, com quem faz sentido comparar: os da carteira e os acompanhados. */
export function peersOf(
  code: string,
  held: readonly { ticker: string; asset_class: AssetClass }[],
  watched: readonly { ticker: string; asset_class: AssetClass }[],
): { kind: AssetClass; codes: string[] } | null {
  const all = [...held, ...watched];
  const kind = all.find((item) => item.ticker === code)?.asset_class;
  if (!kind) return null;
  const same = all.filter((item) => item.asset_class === kind).map((item) => item.ticker);
  return { kind, codes: [...new Set([code, ...same])] };
}
