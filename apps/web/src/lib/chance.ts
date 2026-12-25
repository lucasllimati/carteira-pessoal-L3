/**
 * Chance de bater a meta (Monte Carlo): repete o plano mil vezes com um rendimento que
 * oscila a cada mês e conta em quantas o dinheiro chega. Aqui os valores são `number` de
 * propósito: é uma estimativa estatística, mostrada arredondada, nunca um saldo.
 *
 * O sorteio tem semente fixa: os mesmos números dão sempre a mesma resposta.
 */
import { afterFee, type Plan, taxBps } from "./scenario";

const PATHS = 1000;
const SEED = 20261224;

/** Sorteio de 0 a 1 com semente (mulberry32). */
function random(seed: number): () => number {
  let state = seed;
  return () => {
    state = (state + 0x6d2b79f5) | 0;
    let t = Math.imul(state ^ (state >>> 15), 1 | state);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export type Chance = {
  /** De 0 a 100, arredondada. */
  pct: number;
  /** O líquido no fim, em valores de hoje: 1 em cada 10 fica abaixo, o do meio e 1 em 10 acima. */
  low: number;
  middle: number;
  high: number;
  /** A mesma faixa no começo e no fim de cada ano do plano, para o gráfico. */
  years: { month: number; low: number; middle: number; high: number }[];
};

/** De uma lista ordenada: 1 em cada 10 abaixo, o do meio e 1 em cada 10 acima. */
const spread = (sorted: Float64Array) => ({
  low: sorted[PATHS * 0.1],
  middle: sorted[PATHS * 0.5],
  high: sorted[PATHS * 0.9],
});

export function chanceOf(
  plan: Plan,
  yearlyPct: string,
  volatilityPct: string,
  target: string,
): Chance {
  const next = random(SEED);
  const normal = () => {
    const u = Math.max(next(), Number.EPSILON);
    return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * next());
  };
  const sigma = Number(volatilityPct) / 100 / Math.sqrt(12);
  // A média das mil repetições é a taxa pedida: por isso o desconto de sigma²/2.
  const drift = Math.log(1 + Number(afterFee(yearlyPct, plan.feePct)) / 100) / 12 - sigma ** 2 / 2;
  const inflation = Math.pow(1 + Number(plan.inflationPct) / 100, 1 / 12);
  const raise = 1 + Number(plan.raisePct) / 100;
  // Em cada data quase todo aporte já tem a alíquota do prazo inteiro: basta ela na estimativa.
  const taxAt = (month: number) => Number(taxBps(plan.tax, month)) / 10000;
  const flows = new Float64Array(plan.months + 1);
  const prices = new Float64Array(plan.months + 1);
  let monthly = Number(plan.monthly);
  let index = 1;
  for (let month = 1; month <= plan.months; month += 1) {
    index *= inflation;
    prices[month] = index;
    if (month > 1 && (month - 1) % 12 === 0) monthly *= raise;
    const withdrawing = plan.withdrawFrom > 0 && month >= plan.withdrawFrom;
    if (!(withdrawing && plan.stopWhenWithdrawing)) flows[month] += monthly;
    if (withdrawing) flows[month] -= Number(plan.withdraw) * index;
  }
  for (const item of plan.oneOffs) {
    if (item.month < 1 || item.month > plan.months) continue;
    flows[item.month] += item.kind === "in" ? Number(item.amount) : -Number(item.amount);
  }

  // Uma lista por data mostrada: o começo, cada fim de ano e o prazo.
  const marks: { month: number; tax: number; price: number; nets: Float64Array }[] = [];
  for (let month = 0; month <= plan.months; month += 1) {
    if (month % 12 !== 0 && month !== plan.months) continue;
    const price = month === 0 ? 1 : prices[month];
    marks.push({ month, tax: taxAt(month), price, nets: new Float64Array(PATHS) });
  }
  for (let path = 0; path < PATHS; path += 1) {
    let balance = Number(plan.start);
    let cost = balance;
    marks[0].nets[path] = balance;
    let mark = 1;
    for (let month = 1; month <= plan.months; month += 1) {
      balance *= Math.exp(drift + sigma * normal());
      const flow = flows[month];
      // A saída leva a parte dela do custo; a entrada soma inteira.
      if (flow >= 0) cost += flow;
      else if (balance > 0) cost *= Math.max(0, 1 + flow / balance);
      balance = Math.max(0, balance + flow);
      if (marks[mark]?.month === month) {
        const { tax, price, nets } = marks[mark];
        nets[path] = (balance - Math.max(0, balance - cost) * tax) / price;
        mark += 1;
      }
    }
  }
  for (const { nets } of marks) nets.sort();
  const ends = marks[marks.length - 1].nets;
  const goal = Number(target);
  const reached = ends.reduce((count, end) => count + (end >= goal ? 1 : 0), 0);
  return {
    pct: Math.round((reached / PATHS) * 100),
    ...spread(ends),
    years: marks.map(({ month, nets }) => ({ month, ...spread(nets) })),
  };
}
