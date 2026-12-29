/** "Quando o dinheiro volta": renda fixa por prazo de vencimento, pelo último saldo. */
import { addDays } from "./agenda";
import type { Holding } from "./api";
import { fromCents, toCents } from "./decimal";
import type { IndexKind, TreasuryBond } from "./fixed-income";
import type { CurrencyCode } from "./format";

export const LADDER_LABEL = {
  overdue: "Já venceu",
  month: "Em até 30 dias",
  quarter: "De 31 a 90 dias",
  year: "De 91 dias a 1 ano",
  later: "Depois de 1 ano",
  unknown: "Sem vencimento informado",
} as const;

export type LadderKey = keyof typeof LADDER_LABEL;
export type LadderRow = { key: LadderKey; total: string; count: number };
export type Ladder = { currency: CurrencyCode; rows: LadderRow[] };

// Só destas se espera um vencimento; o resto sem data não entra.
const EXPECTS_DATE = new Set(["renda_fixa", "tesouro"]);

export function ladderKey(date: string | null, today: string): LadderKey {
  if (date === null) return "unknown";
  if (date < today) return "overdue";
  if (date <= addDays(today, 30)) return "month";
  if (date <= addDays(today, 90)) return "quarter";
  return date <= addDays(today, 365) ? "year" : "later";
}

/** Uma escada por moeda em que ao menos um investimento tem vencimento. */
export function maturityLadder(holdings: Holding[], today: string): Ladder[] {
  const open = holdings.filter(
    (h) =>
      !h.closed &&
      toCents(h.current_value) > 0 &&
      (h.maturity_date !== null || EXPECTS_DATE.has(h.asset_class)),
  );
  const currencies = [
    ...new Set(open.filter((h) => h.maturity_date !== null).map((h) => h.currency)),
  ].sort();
  return currencies.map((currency) => {
    const mine = open.filter((h) => h.currency === currency);
    const rows = (Object.keys(LADDER_LABEL) as LadderKey[]).flatMap((key) => {
      const found = mine.filter((h) => ladderKey(h.maturity_date, today) === key);
      if (found.length === 0) return [];
      const total = found.reduce((sum, h) => sum + toCents(h.current_value), BigInt(0));
      return { key, total: fromCents(total), count: found.length };
    });
    return { currency, rows };
  });
}

/** Indexador do gráfico por ano, sempre nesta ordem (e com a mesma cor). */
export const LADDER_INDEX_LABEL = {
  cdi: "CDI",
  selic: "Selic",
  ipca: "IPCA",
  prefixed: "Prefixado",
  other: "Outro ou sem taxa",
} as const;

export type LadderIndex = keyof typeof LADDER_INDEX_LABEL;
export type MaturityYear = {
  /** "2029", ou "2036+" na última coluna, que junta o que vence mais longe. */
  key: string;
  year: number;
  andLater: boolean;
  total: string;
  parts: Record<LadderIndex, string>;
};
export type MaturityYears = {
  currency: CurrencyCode;
  kinds: LadderIndex[];
  years: MaturityYear[];
};

const BOND_INDEX: Record<TreasuryBond, LadderIndex> = {
  selic: "selic",
  prefixado: "prefixed",
  prefixado_juros: "prefixed",
  ipca: "ipca",
  ipca_juros: "ipca",
  igpm_juros: "other",
  renda_mais: "ipca",
  educa_mais: "ipca",
};
/** Um Tesouro Renda+ vence décadas à frente: depois disto, os anos se juntam. */
const MAX_YEARS = 10;

export function indexOf(holding: Holding): LadderIndex {
  const kind: IndexKind | undefined = holding.indexer?.kind;
  if (kind) return kind;
  return holding.treasury ? BOND_INDEX[holding.treasury.bond] : "other";
}

/**
 * Saldo de hoje pelo ano em que vence, separado por indexador, de hoje até o último
 * vencimento (ano sem nada também aparece: é o intervalo sem dinheiro voltando). Moeda em
 * que tudo vence no ano corrente fica fora: uma coluna só não compara nada.
 */
export function maturityYears(holdings: Holding[], today: string): MaturityYears[] {
  const first = Number(today.slice(0, 4));
  const dated = holdings.filter(
    (h) =>
      !h.closed &&
      toCents(h.current_value) > 0 &&
      h.maturity_date !== null &&
      h.maturity_date >= today,
  );
  const yearOf = (h: Holding) => Number((h.maturity_date ?? today).slice(0, 4));
  return [...new Set(dated.map((h) => h.currency))].sort().flatMap((currency) => {
    const mine = dated.filter((h) => h.currency === currency);
    const last = Math.max(...mine.map(yearOf));
    if (last === first) return [];
    const length = Math.min(last - first + 1, MAX_YEARS);
    const all = Object.keys(LADDER_INDEX_LABEL) as LadderIndex[];
    const years = Array.from({ length }, (_, i): MaturityYear => {
      const year = first + i;
      const andLater = i === length - 1 && last > year;
      const found = mine.filter((h) => yearOf(h) === year || (andLater && yearOf(h) > year));
      const add = (list: Holding[]) =>
        fromCents(list.reduce((sum, h) => sum + toCents(h.current_value), BigInt(0)));
      const parts = Object.fromEntries(
        all.map((kind) => [kind, add(found.filter((h) => indexOf(h) === kind))]),
      ) as Record<LadderIndex, string>;
      return { key: `${year}${andLater ? "+" : ""}`, year, andLater, total: add(found), parts };
    });
    const kinds = all.filter((kind) => mine.some((h) => indexOf(h) === kind));
    return [{ currency, kinds, years }];
  });
}
