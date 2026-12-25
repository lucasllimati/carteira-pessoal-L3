/**
 * Motor do simulador: mês a mês, com aporte reajustado, entradas e saídas avulsas,
 * retirada mensal, inflação, taxa de administração e imposto no resgate.
 *
 * Dinheiro em centavos com `BigInt` (regra money-and-dates); só as taxas passam por
 * `number`, arredondadas a 8 casas (são parâmetros, não dinheiro). É uma estimativa:
 * rendimento constante dentro de cada cenário.
 *
 * Imposto (só no resgate, sobre o rendimento, por aporte, o mais antigo sai primeiro):
 * - `regressive`: 22,5% até 180 dias, 20% até 360, 17,5% até 720 e 15% acima
 *   (docs/fiscal/casos/rf-001-liquido-estimado.md). A idade é contada em meses cheios.
 * - `letters`: LCI, LCA, CRI e CRA, 5% nos resgates a partir de 2027 (mesmo caso).
 * - `shares`: 15% sobre o ganho em operações comuns, sem usar a isenção dos R$ 20 mil.
 * - `none`: sem imposto.
 */
import { fromCents, toCents } from "./decimal";
import { interest, monthlyRate, rateUnits } from "./planning";

const ZERO = BigInt(0);
const HALF = BigInt(5000);
const BPS = BigInt(10000);
const INDEX_ONE = BigInt(10) ** BigInt(12);

export type TaxRule = "none" | "letters" | "regressive" | "shares";

/** A partir desta idade em meses, a alíquota não muda mais em nenhuma regra. */
const SETTLED = 24;

/** Alíquota em centésimos de % para um aporte com `age` meses cheios. */
export function taxBps(rule: TaxRule, age: number): bigint {
  if (rule === "none") return ZERO;
  if (rule === "letters") return BigInt(500);
  if (rule === "shares") return BigInt(1500);
  // 6 meses já passam de 180 dias, 12 de 360 e 24 de 720.
  if (age < 6) return BigInt(2250);
  if (age < 12) return BigInt(2000);
  if (age < SETTLED) return BigInt(1750);
  return BigInt(1500);
}

export type OneOff = { month: number; kind: "in" | "out"; amount: string };

export type Plan = {
  start: string;
  monthly: string;
  /** Reajuste do aporte a cada 12 meses, em % ("0" = sempre igual). */
  raisePct: string;
  oneOffs: OneOff[];
  /** Retirada por mês, em valores de hoje, a partir do mês `withdrawFrom` (0 = nunca). */
  withdraw: string;
  withdrawFrom: number;
  /** Parar de aportar quando a retirada começa. */
  stopWhenWithdrawing: boolean;
  inflationPct: string;
  feePct: string;
  tax: TaxRule;
  months: number;
};

export type PlanPoint = {
  month: number;
  /** Saldo bruto. */
  balance: string;
  /** Saldo se resgatasse tudo neste mês, já sem o imposto. */
  net: string;
  /** O líquido em dinheiro de hoje (sem a inflação do período). */
  real: string;
  /** Tudo o que entrou (partida, aportes e entradas avulsas). */
  contributed: string;
  /** Tudo o que saiu, já sem o imposto. */
  withdrawn: string;
  /** Imposto já pago nas retiradas. */
  taxPaid: string;
};

export type PlanResult = {
  points: PlanPoint[];
  /** Primeiro mês em que o dinheiro não cobre a retirada pedida. */
  depletedAt: number | null;
};

type Lot = { born: number; value: bigint; cost: bigint };

/** Fatia `value` × `part` ÷ `whole`, arredondada para baixo (o resto fica no lote). */
const share = (value: bigint, part: bigint, whole: bigint) => (value * part) / whole;

const taxOf = (gain: bigint, bps: bigint) => (gain > ZERO ? (gain * bps + HALF) / BPS : ZERO);

const lotTax = (lot: Lot, rule: TaxRule, month: number) =>
  taxOf(lot.value - lot.cost, taxBps(rule, month - lot.born));

/** Rendimento anual já sem a taxa de administração: (1 + r) × (1 − t) − 1, em %. */
export function afterFee(yearlyPct: string, feePct: string): string {
  return (((1 + Number(yearlyPct) / 100) * (1 - Number(feePct) / 100) - 1) * 100).toFixed(8);
}

/**
 * Tira `wanted` líquido dos lotes, do mais antigo para o mais novo. Devolve o que
 * conseguiu entregar e o imposto pago.
 */
function redeem(lots: Lot[], wanted: bigint, rule: TaxRule, month: number) {
  let missing = wanted;
  let tax = ZERO;
  while (missing > ZERO && lots.length > 0) {
    const lot = lots[0];
    const whole = lot.value - lotTax(lot, rule, month);
    if (whole <= missing) {
      tax += lot.value - whole;
      missing -= whole;
      lots.shift();
      continue;
    }
    // Parte do lote: o bruto que, descontado o imposto na mesma proporção, dá o que falta.
    const gross = (missing * lot.value + whole - BigInt(1)) / whole;
    tax += gross - missing;
    lot.cost -= share(lot.cost, gross, lot.value);
    lot.value -= gross;
    missing = ZERO;
  }
  return { paid: wanted - missing, tax };
}

export function runPlan(plan: Plan, yearlyPct: string): PlanResult {
  const units = rateUnits(monthlyRate(afterFee(yearlyPct, plan.feePct)));
  const inflation = rateUnits(monthlyRate(plan.inflationPct));
  const raise = rateUnits(Number(plan.raisePct).toFixed(8));
  const wantedToday = toCents(plan.withdraw);
  const oneOffs = new Map<number, OneOff[]>();
  for (const item of plan.oneOffs) {
    oneOffs.set(item.month, [...(oneOffs.get(item.month) ?? []), item]);
  }

  let monthly = toCents(plan.monthly);
  let index = INDEX_ONE; // preços: quanto custa hoje o que custava 1 na partida
  let contributed = toCents(plan.start);
  let withdrawn = ZERO;
  let taxPaid = ZERO;
  let depletedAt: number | null = null;
  // O dinheiro que já estava aplicado entra sem ganho a tributar e com a alíquota final.
  const lots: Lot[] =
    contributed > ZERO ? [{ born: -SETTLED, value: contributed, cost: contributed }] : [];
  const points: PlanPoint[] = [];

  const push = (month: number) => {
    let balance = ZERO;
    let due = ZERO;
    for (const lot of lots) {
      balance += lot.value;
      due += lotTax(lot, plan.tax, month);
    }
    const net = balance - due;
    points.push({
      month,
      balance: fromCents(balance),
      net: fromCents(net),
      real: fromCents((net * INDEX_ONE + index / BigInt(2)) / index),
      contributed: fromCents(contributed),
      withdrawn: fromCents(withdrawn),
      taxPaid: fromCents(taxPaid),
    });
  };
  const add = (month: number, amount: bigint) => {
    if (amount <= ZERO) return;
    lots.push({ born: month, value: amount, cost: amount });
    contributed += amount;
  };
  const take = (month: number, amount: bigint) => {
    if (amount <= ZERO) return;
    const { paid, tax } = redeem(lots, amount, plan.tax, month);
    withdrawn += paid;
    taxPaid += tax;
    if (paid < amount && depletedAt === null) depletedAt = month;
  };

  push(0);
  for (let month = 1; month <= plan.months; month += 1) {
    for (const lot of lots) lot.value += interest(lot.value, units);
    index += interest(index, inflation);
    merge(lots, month);
    if (month > 1 && (month - 1) % 12 === 0) monthly += interest(monthly, raise);
    const withdrawing = plan.withdrawFrom > 0 && month >= plan.withdrawFrom;
    if (!(withdrawing && plan.stopWhenWithdrawing)) add(month, monthly);
    for (const item of oneOffs.get(month) ?? []) {
      if (item.kind === "in") add(month, toCents(item.amount));
      else take(month, toCents(item.amount));
    }
    if (withdrawing) take(month, (wantedToday * index) / INDEX_ONE);
    push(month);
  }
  return { points, depletedAt };
}

/** Junta os lotes que já chegaram à alíquota final: em 50 anos seguem no máximo 25. */
function merge(lots: Lot[], month: number): void {
  while (lots.length > 1 && month - lots[1].born >= SETTLED) {
    const [oldest, next] = lots;
    next.value += oldest.value;
    next.cost += oldest.cost;
    lots.shift();
  }
}

/** Primeiro mês em que o líquido, em dinheiro de hoje, alcança a meta. */
export function reachedMonth(result: PlanResult, target: string): number | null {
  const goal = toCents(target);
  return result.points.find((point) => toCents(point.real) >= goal)?.month ?? null;
}

const MAX_SEARCH = BigInt(10) ** BigInt(12); // R$ 10 bilhões por mês

/**
 * Menor aporte mensal (em reais cheios) que chega à meta em `plan.months`, com o resto do
 * plano igual. "0.00" quando já chega sem aportar; `null` quando nem o teto da busca chega.
 */
export function neededMonthly(plan: Plan, yearlyPct: string, target: string): string | null {
  const goal = toCents(target);
  const reaches = (reais: bigint) => {
    const { points } = runPlan({ ...plan, monthly: fromCents(reais * BigInt(100)) }, yearlyPct);
    return toCents(points[points.length - 1].real) >= goal;
  };
  if (reaches(ZERO)) return "0.00";
  let high = BigInt(100);
  while (!reaches(high)) {
    high *= BigInt(4);
    if (high > MAX_SEARCH) return null;
  }
  let low = ZERO;
  while (high - low > BigInt(1)) {
    const middle = (low + high) / BigInt(2);
    if (reaches(middle)) high = middle;
    else low = middle;
  }
  return fromCents(high * BigInt(100));
}

export type YearRow = PlanPoint & { year: number; interest: string };

/** Uma linha por ano (e o fim do prazo): o que entrou, saiu, rendeu e ficou. */
export function yearRows(result: PlanResult): YearRow[] {
  const last = result.points.length - 1;
  return result.points
    .filter((p) => p.month > 0 && (p.month % 12 === 0 || p.month === last))
    .map((p) => ({
      ...p,
      year: Math.ceil(p.month / 12),
      interest: fromCents(
        toCents(p.balance) + toCents(p.withdrawn) + toCents(p.taxPaid) - toCents(p.contributed),
      ),
    }));
}

/** A tabela do ano em CSV para planilha (ponto e vírgula e vírgula decimal). */
export function scenariosCsv(scenarios: { name: string; result: PlanResult }[]): string {
  const field = (value: string) => value.replace(".", ",");
  const lines = scenarios.flatMap(({ name, result }) =>
    yearRows(result).map((row) =>
      [
        name,
        String(row.year),
        ...[
          row.contributed,
          row.withdrawn,
          row.interest,
          row.taxPaid,
          row.balance,
          row.net,
          row.real,
        ].map(field),
      ].join(";"),
    ),
  );
  return (
    "\ufeff" +
    [
      "Cenário;Ano;Total que entrou;Total que saiu;Rendimento;Imposto pago;Saldo bruto;Saldo líquido;Líquido em valores de hoje",
      ...lines,
    ].join("\r\n") +
    "\r\n"
  );
}
