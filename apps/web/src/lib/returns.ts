/**
 * Rentabilidade (ADR 0015) na tela: começo do período escolhido, índice base 100 → %
 * e a grade ano × mês. Os % chegam prontos da API (string decimal); aqui só se arruma.
 */
import { getReturns } from "./api";
import type { ComparedAsset, PortfolioReturns, ReturnsBenchmark } from "./api";
import { subtractMoney } from "./decimal";
import { formatPercent } from "./format";

export type ReturnsPeriod = "12m" | "5y" | "all";

export const PERIOD_LABEL: Record<ReturnsPeriod, string> = {
  "12m": "12 meses",
  "5y": "5 anos",
  all: "Tudo",
};

/** AAAA-MM-DD de um ou cinco anos antes de `today` (último dia do mês se não houver). */
export function periodStart(period: ReturnsPeriod, today: string): string | null {
  if (period === "all") return null;
  const [year, month, day] = today.split("-").map(Number);
  const target = year - (period === "12m" ? 1 : 5);
  const last = new Date(Date.UTC(target, month, 0)).getUTCDate();
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${target}-${pad(month)}-${pad(Math.min(day, last))}`;
}

/** "110.0000" → "10.00": a variação desde o início, em % com duas casas (texto). */
export function indexPct(index: string): string {
  const [whole, fraction = ""] = index.split(".");
  // Centésimos de ponto sem `number`: índice × 100 em inteiro, menos 10000 (= 100,00).
  const scaled = BigInt(whole) * BigInt(10000) + BigInt(fraction.padEnd(4, "0").slice(0, 4));
  const diff = scaled - BigInt(1000000);
  // Arredonda as duas casas extras meio para o par.
  const negative = diff < BigInt(0);
  const abs = negative ? -diff : diff;
  let cents = abs / BigInt(100);
  const rest = abs % BigInt(100);
  if (rest > BigInt(50) || (rest === BigInt(50) && cents % BigInt(2) === BigInt(1))) {
    cents += BigInt(1);
  }
  const text = `${cents / BigInt(100)}.${(cents % BigInt(100)).toString().padStart(2, "0")}`;
  return negative && cents !== BigInt(0) ? `-${text}` : text;
}

type Cell = { portfolio: string; cdi: string | null };

export type YearRow = { year: number; months: (Cell | null)[]; total: Cell | null };

/** Anos (o mais recente primeiro) com os 12 meses (null sem dado) e o total do ano. */
export function monthGrid(
  months: PortfolioReturns["months"],
  years: PortfolioReturns["years"],
): YearRow[] {
  const byYear = new Map<number, YearRow>();
  for (const y of years) {
    byYear.set(y.year, {
      year: y.year,
      months: Array.from({ length: 12 }, () => null),
      total: { portfolio: y.portfolio, cdi: y.cdi },
    });
  }
  for (const m of months) {
    const year = Number(m.month.slice(0, 4));
    const row = byYear.get(year) ?? {
      year,
      months: Array.from({ length: 12 }, () => null),
      total: null,
    };
    row.months[Number(m.month.slice(5, 7)) - 1] = { portfolio: m.portfolio, cdi: m.cdi };
    byYear.set(year, row);
  }
  return [...byYear.values()].sort((a, b) => b.year - a.year);
}

export type YearComparison = {
  year: number;
  portfolio: string;
  /** Por índice: o % do ano e a carteira menos ele, em pontos percentuais. */
  indexes: Partial<Record<string, { pct: string; ahead: string }>>;
};

export const MAX_COMPARED = 3;

/** A chave de um ativo escolhido entre as séries: nunca se confunde com a de um índice. */
export const assetKey = (code: string) => `ativo:${code}`;

/** Junta um código digitado à lista: o motivo da recusa, ou a lista nova. */
export function addCompared(
  codes: string[],
  typed: string,
): { codes: string[] } | { problem: string } {
  const code = typed.trim().toUpperCase();
  if (!/^[A-Z0-9][A-Z0-9.-]{0,11}$/.test(code)) {
    return { problem: "Digite o código do ativo, como PETR4, AAPL ou BTC." };
  }
  if (codes.includes(code)) return { problem: `${code} já está no gráfico.` };
  if (codes.length >= MAX_COMPARED) {
    return { problem: `Cabem até ${MAX_COMPARED} ativos. Tire um para pôr outro.` };
  }
  return { codes: [...codes, code] };
}

/** A carteira contra os índices e ativos escolhidos em cada ano, do mais recente ao mais antigo. */
export function yearComparisons(
  years: PortfolioReturns["years"],
  keys: string[],
  assets: ComparedAsset[] = [],
): YearComparison[] {
  return [...years]
    .sort((a, b) => b.year - a.year)
    .map((y) => {
      const indexes: YearComparison["indexes"] = {};
      for (const key of keys) {
        const asset = assets.find((a) => assetKey(a.code) === key);
        const pct = asset
          ? asset.years.find((a) => a.year === y.year)?.pct
          : key === "portfolio"
            ? null
            : y[key as Exclude<ReturnsBenchmark, "portfolio">];
        if (pct != null) indexes[key] = { pct, ahead: subtractMoney(y.portfolio, pct) };
      }
      return { year: y.year, portfolio: y.portfolio, indexes };
    });
}

/** "+2,10 p.p.": diferença entre dois percentuais (pontos percentuais, não %). */
export function formatPoints(value: string, hidden: boolean): string {
  return `${formatPercent(value, hidden).replace("%", "")} p.p.`;
}

const DAY_MS = 86_400_000;

/**
 * Rentabilidade ao ano (CAGR) de um % do período entre duas datas AAAA-MM-DD, com duas
 * casas: (1 + r)^(365 / dias) − 1. Abaixo de um ano dá `null`: anualizar meses
 * exageraria o número. Conta em `number` como as taxas do simulador (só exibição).
 */
export function annualized(periodPct: string | null, start: string, end: string): string | null {
  if (periodPct === null) return null;
  const days = (Date.parse(`${end}T00:00:00Z`) - Date.parse(`${start}T00:00:00Z`)) / DAY_MS;
  const growth = 1 + Number(periodPct) / 100;
  if (!(days >= 365) || !(growth > 0)) return null;
  return ((Math.pow(growth, 365 / days) - 1) * 100).toFixed(2);
}

/** Quanto do CDI a carteira fez no mesmo período, em % inteiro. Sem CDI positivo ou com a
 * carteira no negativo, `null`: "−20% do CDI" não diz nada (o CDI fica ao lado). */
export function shareOfCdi(portfolioPct: string | null, cdiPct: string | null): string | null {
  if (portfolioPct === null || cdiPct === null) return null;
  const cdi = Number(cdiPct);
  if (!(cdi > 0) || Number(portfolioPct) < 0) return null;
  return Math.round((Number(portfolioPct) / cdi) * 100).toString();
}

/**
 * A carteira inteira em reais. Se faltar o dólar de algum dia, a soma não sai (ADR 0019): em
 * vez de nada, vem só a parte em reais, ainda marcada com `fx_missing` para a tela avisar.
 */
export async function returnsInReais(dollars: boolean): Promise<PortfolioReturns> {
  const whole = await getReturns("BRL", true, null, dollars);
  if (!whole.fx_missing) return whole;
  return { ...(await getReturns("BRL", true, null, false)), fx_missing: true };
}

export type GainLine = { gain: string; income: string; pct: string | null; cdi: string | null };

export type GainSummary = {
  month: GainLine | null;
  year: GainLine | null;
  total: (GainLine & { since: string }) | null;
};

/**
 * Ganho em dinheiro e % do mês e do ano de `today` e desde o início (a série inteira),
 * com o CDI do mesmo período. Mês ou ano ainda sem ponto ficam vazios: o último da
 * série seria outro período.
 */
export function gainSummary(data: PortfolioReturns, today: string): GainSummary | null {
  if (data.period_gain === null || data.points.length === 0) return null;
  const month = data.months.find((m) => m.month === today.slice(0, 7));
  const year = data.years.find((y) => y.year === Number(today.slice(0, 4)));
  return {
    month: month
      ? { gain: month.gain, income: month.income, pct: month.portfolio, cdi: month.cdi }
      : null,
    year: year
      ? { gain: year.gain, income: year.income, pct: year.portfolio, cdi: year.cdi }
      : null,
    total: {
      gain: data.period_gain.gain,
      income: data.period_gain.income,
      pct: data.totals.portfolio ?? null,
      cdi: data.totals.cdi ?? null,
      since: data.points[0].date,
    },
  };
}
