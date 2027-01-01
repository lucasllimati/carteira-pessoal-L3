/**
 * Rankings, oportunidades e recomendação de compra da tela de análise, a partir dos
 * números que a API já devolve (strings decimais). A ordem compara os decimais de
 * forma exata (`compareDecimal`, com `BigInt`), nunca com `number`.
 */
import type { ClassSlice, Position, ValuePoint, WatchItem } from "./api";
import { classKey } from "./class-key";
import type { Limits } from "./concentration";
import type { CurrencyCode } from "./format";

const DECIMAL = /^(-?)(\d+)(?:\.(\d+))?$/;
// Sem literais BigInt (como 0n): o alvo do TypeScript do projeto é anterior ao ES2020.
const TEN = BigInt(10);
/** "Perto do preço médio": até 5% acima dele. */
const NEAR_AVERAGE = "5";

function parts(value: string): { units: bigint; scale: number } {
  const match = DECIMAL.exec(value.trim());
  if (!match) throw new Error(`Número inválido: ${value}`);
  const [, sign, whole, fraction = ""] = match;
  const units = BigInt(whole + fraction);
  return { units: sign === "-" ? -units : units, scale: fraction.length };
}

function power(exponent: number): bigint {
  let result = BigInt(1);
  for (let i = 0; i < exponent; i += 1) result *= TEN;
  return result;
}

/** < 0 se a < b, 0 se iguais, > 0 se a > b (exato, sem float). */
export function compareDecimal(a: string, b: string): number {
  const left = parts(a);
  const right = parts(b);
  const scale = Math.max(left.scale, right.scale);
  const x = left.units * power(scale - left.scale);
  const y = right.units * power(scale - right.scale);
  return x === y ? 0 : x < y ? -1 : 1;
}

const isNegative = (value: string) => compareDecimal(value, "0") < 0;

export type RankingKind = "weight" | "invested" | "market" | "loss" | "drop" | "income";

export type RankingItem = { ticker: string; currency: CurrencyCode; value: string };

const PICK: Record<RankingKind, (p: Position) => string | null> = {
  weight: (p) => p.weight_pct,
  invested: (p) => p.total_cost,
  market: (p) => p.market_value ?? p.total_cost,
  loss: (p) =>
    p.unrealized_profit !== null && isNegative(p.unrealized_profit) ? p.unrealized_profit : null,
  drop: (p) =>
    p.day_change_pct !== null && isNegative(p.day_change_pct) ? p.day_change_pct : null,
  income: (p) => (compareDecimal(p.income_received, "0") > 0 ? p.income_received : null),
};

/** Do pior para o melhor em prejuízo e quedas; do maior para o menor no resto. */
const ASCENDING: ReadonlySet<RankingKind> = new Set(["loss", "drop"]);

export function rankings(positions: Position[], kind: RankingKind, limit = 5): RankingItem[] {
  const items = positions.flatMap((p) => {
    const value = PICK[kind](p);
    return value === null ? [] : [{ ticker: p.ticker, currency: p.currency, value }];
  });
  const direction = ASCENDING.has(kind) ? 1 : -1;
  items.sort(
    (a, b) => direction * compareDecimal(a.value, b.value) || a.ticker.localeCompare(b.ticker),
  );
  return items.slice(0, limit);
}

export type OpportunityTag = "below_average" | "near_average" | "below_ceiling" | "above_ceiling";

export type Opportunity = {
  ticker: string;
  currency: CurrencyCode;
  source: "carteira" | "acompanhamento";
  price: string;
  vsAverage: string | null;
  ceilingGap: string | null;
  /** Preço médio (PM) da posição; a lista de acompanhamento não tem. */
  averageCost: string | null;
  /** Preço teto definido pela pessoa (ou sugerido), se houver. */
  ceilingPrice: string | null;
  tags: OpportunityTag[];
  /** Dia da cotação (`null`: a lista de acompanhamento não informa). */
  quotedOn: string | null;
  /** Peso do ativo na carteira, em % (`null` para quem só é acompanhado). */
  weight: string | null;
  /** Já passou do limite por ativo: comprar mais aumenta a concentração. */
  overLimit: boolean;
  /** A nota de quem é só acompanhado (1 a 5); `null` sem nota ou se já está na carteira. */
  priority: number | null;
};

/** Sem limite escolhido, nada passa dele (o mesmo valor de `NO_LIMITS` em `concentration`). */
const NO_ASSET_LIMIT: Limits = { asset: null, class: null };

/** O peso (na carteira inteira da moeda) já passou do limite por ativo. */
export const passesAssetLimit = (weight: string | null, limits: Limits) =>
  weight !== null && limits.asset !== null && compareDecimal(weight, limits.asset) > 0;

function tags(vsAverage: string | null, ceilingGap: string | null): OpportunityTag[] {
  const result: OpportunityTag[] = [];
  if (vsAverage !== null) {
    if (compareDecimal(vsAverage, "0") <= 0) result.push("below_average");
    else if (compareDecimal(vsAverage, NEAR_AVERAGE) <= 0) result.push("near_average");
  }
  if (ceilingGap !== null) {
    result.push(compareDecimal(ceilingGap, "0") >= 0 ? "below_ceiling" : "above_ceiling");
  }
  return result;
}

/** Do mais folgado ao mais apertado em relação ao teto; sem teto, por último. */
function byCeilingRoom(a: string | null, b: string | null): number {
  if (a === null || b === null) return a === b ? 0 : a === null ? 1 : -1;
  return -compareDecimal(a, b);
}

/**
 * Ativos com cotação, da carteira e da lista de acompanhamento: primeiro os abaixo do
 * preço teto, do mais folgado ao mais apertado. A lista não se ordena pelo preço médio:
 * ele é o que a pessoa pagou, não um sinal de preço bom (revisão 2026-12-23, E7).
 * `overLimit` marca quem já passou do limite por ativo.
 */
export function opportunities(
  positions: Position[],
  watch: WatchItem[],
  limits: Limits = NO_ASSET_LIMIT,
): Opportunity[] {
  const held = new Set(positions.map((p) => p.ticker));
  const rows: Opportunity[] = [
    ...positions.flatMap((p) =>
      p.market_price === null
        ? []
        : [
            {
              ticker: p.ticker,
              currency: p.currency,
              source: "carteira" as const,
              price: p.market_price,
              vsAverage: p.price_vs_average_pct,
              ceilingGap: p.ceiling_gap_pct,
              averageCost: p.average_cost,
              ceilingPrice: p.ceiling_price,
              tags: tags(p.price_vs_average_pct, p.ceiling_gap_pct),
              quotedOn: p.quote_as_of,
              weight: p.weight_pct,
              overLimit: passesAssetLimit(p.weight_pct, limits),
              priority: null,
            },
          ],
    ),
    ...watch.flatMap((w) =>
      w.market_price === null || held.has(w.ticker)
        ? []
        : [
            {
              ticker: w.ticker,
              currency: w.currency,
              source: "acompanhamento" as const,
              price: w.market_price,
              vsAverage: null,
              ceilingGap: w.ceiling_gap_pct,
              averageCost: null,
              ceilingPrice: w.ceiling_price,
              tags: tags(null, w.ceiling_gap_pct),
              quotedOn: w.quote_as_of,
              weight: null,
              overLimit: false,
              priority: w.priority,
            },
          ],
    ),
  ];
  const belowCeiling = (row: Opportunity) => (row.tags.includes("below_ceiling") ? 0 : 1);
  rows.sort(
    (a, b) =>
      belowCeiling(a) - belowCeiling(b) ||
      byCeilingRoom(a.ceilingGap, b.ceilingGap) ||
      a.ticker.localeCompare(b.ticker),
  );
  return rows;
}

/** A situação do preço pelos critérios da pessoa: o que pagou e o teto que definiu. */
export type Situation = "all" | "below_average" | "below_ceiling" | "above_ceiling";

export const inSituation = (rows: readonly Opportunity[], situation: Situation) =>
  situation === "all" ? [...rows] : rows.filter((row) => row.tags.includes(situation));

export type HomeOpportunity = Opportunity;

/**
 * Oportunidades da Visão geral: só quem está abaixo do preço médio ou do preço teto, com
 * o peso na carteira e um aviso quando ele já passou do limite por ativo.
 */
export function homeOpportunities(
  positions: Position[],
  watch: WatchItem[],
  limits: Limits,
): HomeOpportunity[] {
  return opportunities(positions, watch, limits).filter(
    (row) => row.tags.includes("below_average") || row.tags.includes("below_ceiling"),
  );
}

export type Recommendation = {
  ticker: string;
  currency: CurrencyCode;
  missing: string;
  tags: OpportunityTag[];
};

type Candidate = Recommendation & { overLimit: boolean };

/** A meta da classe, como `GET /portfolio` devolve em `classes`. */
export type ClassGap = Pick<
  ClassSlice,
  "currency" | "asset_class" | "custom_class" | "target_pct" | "target_gap"
>;

/**
 * Quem está abaixo da meta na classe e não passou do teto, pelo que falta em R$. Segue a
 * regra do plano de aporte (`domain/portfolio/rebalance.py`): classe com meta e já na meta
 * ou acima não recebe nada, então os ativos dela ficam de fora; sem meta na classe, vale só
 * a meta do ativo. Quem já passou do limite por ativo também fica de fora (comprar mais
 * concentra a carteira); `heldBackByLimit` diz quem foi.
 */
export function buyRecommendations(
  positions: Position[],
  classes: readonly ClassGap[] = [],
  limits: Limits = NO_ASSET_LIMIT,
): Recommendation[] {
  return candidates(positions, classes, limits)
    .filter((row) => !row.overLimit)
    .map((row) => ({
      ticker: row.ticker,
      currency: row.currency,
      missing: row.missing,
      tags: row.tags,
    }));
}

/** Os que seriam recomendados, mas passaram do limite por ativo (para a tela explicar). */
export function heldBackByLimit(
  positions: Position[],
  classes: readonly ClassGap[] = [],
  limits: Limits = NO_ASSET_LIMIT,
): string[] {
  return candidates(positions, classes, limits)
    .filter((row) => row.overLimit)
    .map((row) => row.ticker);
}

function candidates(
  positions: Position[],
  classes: readonly ClassGap[],
  limits: Limits,
): Candidate[] {
  const full = new Set(
    classes
      .filter(
        (c) =>
          c.target_pct !== null && c.target_gap !== null && compareDecimal(c.target_gap, "0") <= 0,
      )
      .map((c) => `${c.currency}:${classKey(c)}`),
  );
  const rows = positions.flatMap((p) => {
    if (full.has(`${p.currency}:${classKey(p)}`)) return [];
    if (p.target_gap === null || compareDecimal(p.target_gap, "0") <= 0) return [];
    if (p.ceiling_gap_pct !== null && isNegative(p.ceiling_gap_pct)) return [];
    return [
      {
        ticker: p.ticker,
        currency: p.currency,
        missing: p.target_gap,
        tags: tags(p.price_vs_average_pct, p.ceiling_gap_pct).filter(
          (tag) => tag !== "near_average",
        ),
        overLimit: passesAssetLimit(p.weight_pct, limits),
      },
    ];
  });
  rows.sort((a, b) => -compareDecimal(a.missing, b.missing) || a.ticker.localeCompare(b.ticker));
  return rows;
}

/** Os últimos `months` meses até o último ponto (datas ISO comparam como texto). */
export function lastMonths(points: ValuePoint[], months: number | null): ValuePoint[] {
  if (months === null || points.length === 0) return points;
  const last = points[points.length - 1].date;
  const [year, month, day] = last.split("-").map(Number);
  // O mesmo dia, `months` meses antes (o dia 31 cai no último dia do mês, se não existir).
  const target = year * 12 + (month - 1) - months;
  const startYear = Math.floor(target / 12);
  const startMonth = (target % 12) + 1;
  const lastDay = new Date(Date.UTC(startYear, startMonth, 0)).getUTCDate();
  const start = `${startYear}-${String(startMonth).padStart(2, "0")}-${String(Math.min(day, lastDay)).padStart(2, "0")}`;
  return points.filter((point) => point.date >= start || point === points[points.length - 1]);
}

/**
 * O último ponto de cada mês (e o de hoje, que é o último da série): resumo mensal da
 * série diária para as barras de ganho de capital e a tabela do leitor de tela.
 */
export function monthEnds(points: ValuePoint[]): ValuePoint[] {
  return points.filter(
    (point, index) =>
      index === points.length - 1 || points[index + 1].date.slice(0, 7) !== point.date.slice(0, 7),
  );
}

/** Dias desde 1970 de uma data AAAA-MM-DD (para posicionar pontos pela data). */
export function dayNumber(isoDate: string): number {
  const [year, month, day] = isoDate.slice(0, 10).split("-").map(Number);
  return Date.UTC(year, month - 1, day) / 86_400_000;
}

/** O índice do ponto com a data mais próxima de `target` (dias ordenados). */
export function nearestDay(days: number[], target: number): number {
  if (days.length === 0) return 0;
  let low = 0;
  let high = days.length - 1;
  while (low < high) {
    const middle = Math.floor((low + high) / 2);
    if (days[middle] < target) low = middle + 1;
    else high = middle;
  }
  return low > 0 && target - days[low - 1] <= days[low] - target ? low - 1 : low;
}

/** O ponto sob uma posição horizontal (0 a 1) num eixo de datas. */
export function pointAt(fraction: number, days: number[]): number {
  if (days.length <= 1) return 0;
  const clamped = Math.min(1, Math.max(0, fraction));
  return nearestDay(days, days[0] + clamped * (days[days.length - 1] - days[0]));
}

/** Até `max` rótulos em datas igualmente espaçadas, sempre com o primeiro e o último. */
export function labelIndexes(days: number[], max: number): number[] {
  if (days.length <= max) return days.map((_, index) => index);
  const span = days[days.length - 1] - days[0];
  const chosen = Array.from({ length: max }, (_, slot) =>
    nearestDay(days, days[0] + (slot * span) / (max - 1)),
  );
  return [...new Set(chosen)];
}
