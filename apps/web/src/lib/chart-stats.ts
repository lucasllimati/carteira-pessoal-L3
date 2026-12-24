/**
 * Os números que acompanham os gráficos (totais, médias, melhor e pior mês), tirados das
 * mesmas linhas que são desenhadas. Dinheiro só em centavos (`decimal.ts`); os percentuais
 * da rentabilidade viram `number` apenas para ordenar, e o texto original é o exibido.
 */
import { divideMoney, subtractMoney, sumMoney, toCents } from "./decimal";

export type KeyedAmount = { key: string; amount: string };

const ZERO = BigInt(0);

const isZero = (value: string) => toCents(value) === ZERO;
const isMore = (a: string, b: string) => toCents(a) > toCents(b);

function highest(rows: KeyedAmount[]): KeyedAmount {
  return rows.reduce((best, row) => (isMore(row.amount, best.amount) ? row : best));
}

function lowest(rows: KeyedAmount[]): KeyedAmount {
  return rows.reduce((worst, row) => (isMore(worst.amount, row.amount) ? row : worst));
}

/** Tira os meses vazios do começo: histórico menor que a janela não dilui a média. */
function fromFirst<T>(rows: T[], moved: (row: T) => boolean): T[] {
  const first = rows.findIndex(moved);
  return first < 0 ? [] : rows.slice(first);
}

/**
 * Média móvel de 12 meses de cada linha (meses seguidos, do primeiro provento em diante,
 * como a série de `GET /income`): a soma dos 12 que terminam nela dividida por quantos
 * existem, no máximo 12. A mesma regra da análise de proventos na API.
 */
export function rollingAverages(rows: KeyedAmount[], window = 12) {
  return rows.map((_, index) => {
    const slice = rows.slice(Math.max(0, index - window + 1), index + 1);
    return {
      amount: divideMoney(sumMoney(slice.map((row) => row.amount)), slice.length),
      months: slice.length,
    };
  });
}

export function amountStats(rows: KeyedAmount[]) {
  const since = fromFirst(rows, (row) => !isZero(row.amount));
  if (since.length === 0) return null;
  const total = sumMoney(since.map((row) => row.amount));
  return {
    total,
    months: since.length,
    average: divideMoney(total, since.length),
    best: highest(since),
  };
}

/** De onde vem a projeção de proventos: real lançado, estimado pela data com que passou e
 * anunciado com a data com por vir (pela quantidade de hoje), cada um somado à parte. */
export function outlookParts(months: { recorded: string; estimated: string; announced: string }[]) {
  return {
    recorded: sumMoney(months.map((m) => m.recorded)),
    estimated: sumMoney(months.map((m) => m.estimated)),
    announced: sumMoney(months.map((m) => m.announced)),
  };
}

export function tradeStats(flows: { month: string; bought: string; sold: string }[]) {
  const since = fromFirst(flows, (f) => !isZero(f.bought) || !isZero(f.sold));
  if (since.length === 0) return null;
  const bought = sumMoney(since.map((f) => f.bought));
  const sold = sumMoney(since.map((f) => f.sold));
  const net = subtractMoney(bought, sold);
  return { bought, sold, net, netAverage: divideMoney(net, since.length), months: since.length };
}

export function cashflowStats(flows: { income: string; expense: string }[]) {
  const active = flows.filter((f) => !isZero(f.income) || !isZero(f.expense));
  if (active.length === 0) return null;
  const income = divideMoney(sumMoney(active.map((f) => f.income)), active.length);
  const expense = divideMoney(sumMoney(active.map((f) => f.expense)), active.length);
  return {
    months: active.length,
    income,
    expense,
    net: subtractMoney(income, expense),
    positive: active.filter((f) => isMore(f.income, f.expense)).length,
  };
}

export function budgetStats(
  rows: { month: string; total: string; hasBudget: boolean; over: boolean }[],
) {
  if (rows.length === 0) return null;
  const total = sumMoney(rows.map((r) => r.total));
  return {
    total,
    average: divideMoney(total, rows.length),
    heaviest: highest(rows.map((r) => ({ key: r.month, amount: r.total }))),
    withBudget: rows.filter((r) => r.hasBudget).length,
    over: rows.filter((r) => r.over).length,
  };
}

export function yieldStats(months: { month: string; amount: string; known: boolean }[]) {
  const known = months.filter((m) => m.known).map((m) => ({ key: m.month, amount: m.amount }));
  if (known.length === 0) return null;
  const total = sumMoney(known.map((m) => m.amount));
  return {
    total,
    average: divideMoney(total, known.length),
    known: known.length,
    unknown: months.length - known.length,
    best: highest(known),
    worst: lowest(known),
  };
}

type EvolutionPoint = { date: string; invested: string; gain: string; income: string };
type FlowPoint = EvolutionPoint & { contributed: string };

/** O que mudou do primeiro ao último ponto mostrado. */
/**
 * O que mudou do começo ao fim do período. `contributed` é o dinheiro novo (compras com
 * custos menos o líquido das vendas), a mesma conta de "Compras e vendas por mês", só a bolsa; `invested` é
 * o custo das posições, que numa venda cai pelo custo e não pelo que voltou.
 */
export function periodChange(points: FlowPoint[]) {
  const first = points[0];
  const last = points.at(-1);
  if (!first || !last || points.length < 2) return null;
  return {
    since: first.date,
    contributed: subtractMoney(last.contributed, first.contributed),
    invested: subtractMoney(last.invested, first.invested),
    gain: subtractMoney(last.gain, first.gain),
    income: subtractMoney(last.income, first.income),
  };
}

/** Em qual mês o ganho de capital mais subiu e mais caiu (recebe um ponto por fim de mês). */
export function gainStats(ends: EvolutionPoint[]) {
  const changes = ends.slice(1).map((point, index) => ({
    key: point.date.slice(0, 7),
    amount: subtractMoney(point.gain, ends[index].gain),
  }));
  if (changes.length === 0) return null;
  return { best: highest(changes), worst: lowest(changes) };
}

export function returnStats(months: { month: string; portfolio: string; cdi: string | null }[]) {
  if (months.length === 0) return null;
  const rows = months.map((m) => ({ key: m.month, amount: m.portfolio }));
  const compared = months.filter((m) => m.cdi !== null);
  return {
    months: months.length,
    positive: months.filter((m) => Number(m.portfolio) > 0).length,
    withCdi: compared.length,
    aboveCdi: compared.filter((m) => Number(m.portfolio) > Number(m.cdi)).length,
    best: rows.reduce((a, b) => (Number(b.amount) > Number(a.amount) ? b : a)),
    worst: rows.reduce((a, b) => (Number(b.amount) < Number(a.amount) ? b : a)),
  };
}
