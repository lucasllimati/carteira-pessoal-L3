/** Dos campos do simulador (texto digitado) ao plano que o motor entende, com os erros. */
import { toCents } from "./decimal";
import { DECIMAL_HINT, parseDecimalInput } from "./forms";
import { monthlyRate, realYearlyRate, targetForIncome } from "./planning";
import { afterFee, type OneOff, type Plan, taxBps, type TaxRule } from "./scenario";

export type Goal = "amount" | "income";
export type RateKind = "yearly" | "cdi" | "ipca";
export type ScenarioKey = "low" | "base" | "high";

export const SCENARIOS: { key: ScenarioKey; name: string }[] = [
  { key: "low", name: "Conservador" },
  { key: "base", name: "Base" },
  { key: "high", name: "Otimista" },
];

export const TAX_OPTIONS: { value: TaxRule; label: string }[] = [
  { value: "regressive", label: "Renda fixa e Tesouro (22,5% a 15%)" },
  { value: "letters", label: "LCI, LCA, CRI e CRA (5%)" },
  { value: "shares", label: "Ações e ETFs (15% do ganho)" },
  { value: "none", label: "Sem imposto" },
];

export type OneOffField = { id: number; kind: "in" | "out"; year: string; amount: string };

export type SimulatorFields = {
  goal: Goal;
  start: string;
  monthly: string;
  target: string;
  years: string;
  rateKind: RateKind;
  low: string;
  base: string;
  high: string;
  inflation: string;
  raise: string;
  fee: string;
  tax: TaxRule;
  withdraw: string;
  withdrawYear: string;
  keepInvesting: boolean;
  volatility: string;
  oneOffs: OneOffField[];
};

export type FieldErrors = Partial<Record<string, string>>;

export type SimulatorInput = {
  plan: Plan;
  /** Rendimento nominal ao ano de cada cenário, em %. */
  rates: Record<ScenarioKey, string>;
  /** A meta em patrimônio (na renda desejada, quanto precisa ter); `null` = impossível. */
  target: string | null;
  volatility: string;
};

export const MAX_YEARS = 50;
const MAX_CENTS = BigInt(10) ** BigInt(15); // R$ 10 trilhões
const MAX_RATE = 1000;
const MAX_VOLATILITY = 100;

/** Diferença, em pontos, entre o cenário base e os outros dois, até a pessoa mudar. */
const SPREAD = 3;

/** "10,5" e −3 → "7,5", sem descer de zero. */
export function shiftRate(base: string, points: number): string {
  const value = parseDecimalInput(base, 4);
  if (value === null) return base;
  const shifted = Math.max(0, Number(value) + points);
  return String(Math.round(shifted * 10000) / 10000).replace(".", ",");
}

/** Os três rendimentos de partida: em % do CDI a distância é maior, por ser outra escala. */
export function defaultRates(kind: RateKind, base: string): Record<ScenarioKey, string> {
  const spread = kind === "cdi" ? SPREAD * 5 : SPREAD;
  return { low: shiftRate(base, -spread), base, high: shiftRate(base, spread) };
}

/** A taxa digitada em rendimento nominal ao ano. */
export function nominalRate(
  kind: RateKind,
  value: string,
  cdi: string | null,
  inflation: string,
): string {
  if (kind === "cdi") return ((Number(cdi ?? "0") * Number(value)) / 100).toFixed(8);
  if (kind === "ipca") {
    return (((1 + Number(inflation) / 100) * (1 + Number(value) / 100) - 1) * 100).toFixed(8);
  }
  return value;
}

export function readSimulator(
  fields: SimulatorFields,
  cdi: string | null,
): { input: SimulatorInput; errors: null } | { input: null; errors: FieldErrors } {
  const errors: FieldErrors = {};
  const money = (key: string, text: string, optional = false): string => {
    if (optional && text.trim() === "") return "0";
    const value = parseDecimalInput(text, 2);
    if (value === null) errors[key] = `Informe um valor (${DECIMAL_HINT}).`;
    else if (toCents(value) > MAX_CENTS) errors[key] = "Use até R$ 10 trilhões.";
    return value ?? "0";
  };
  const percent = (key: string, text: string, max = MAX_RATE): string => {
    const value = text.trim() === "" ? "0" : parseDecimalInput(text, 4);
    if (value === null || Number(value) > max) {
      errors[key] = `Use de 0% a ${max.toLocaleString("pt-BR")}%.`;
    }
    return value ?? "0";
  };
  const year = (key: string, text: string, max: number): number => {
    const value = /^\d{1,2}$/.test(text.trim()) ? Number(text) : 0;
    if (value < 1 || value > max) errors[key] = `Use de 1 a ${max}.`;
    return value;
  };

  const years = year("years", fields.years, MAX_YEARS);
  const inflation = percent("inflation", fields.inflation);
  const fee = percent("fee", fields.fee, 20);
  const typed = { low: fields.low, base: fields.base, high: fields.high };
  const rates = Object.fromEntries(
    SCENARIOS.map(({ key }) => [
      key,
      nominalRate(fields.rateKind, percent(key, typed[key]), cdi, inflation),
    ]),
  ) as Record<ScenarioKey, string>;
  const withdraw = money("withdraw", fields.withdraw, true);
  const withdrawing = toCents(withdraw) > BigInt(0);
  const oneOffs: OneOff[] = fields.oneOffs.map((item) => ({
    // No fim do ano escolhido: "ano 1" é daqui a 12 meses.
    month: year(`year-${item.id}`, item.year, Math.max(years, 1)) * 12,
    kind: item.kind,
    amount: money(`amount-${item.id}`, item.amount),
  }));
  const plan: Plan = {
    start: money("start", fields.start),
    monthly: money("monthly", fields.monthly),
    raisePct: percent("raise", fields.raise, 100),
    oneOffs,
    withdraw,
    withdrawFrom: withdrawing
      ? (year("withdrawYear", fields.withdrawYear, Math.max(years, 1)) - 1) * 12 + 1
      : 0,
    stopWhenWithdrawing: !fields.keepInvesting,
    inflationPct: inflation,
    feePct: fee,
    tax: fields.tax,
    months: years * 12,
  };
  const wanted = money("target", fields.target);
  const volatility = percent("volatility", fields.volatility, MAX_VOLATILITY);
  if (Object.keys(errors).length > 0) return { input: null, errors };
  const target = fields.goal === "amount" ? wanted : wealthForIncome(wanted, plan, rates.base);
  return { input: { plan, rates, target, volatility }, errors: null };
}

/**
 * Patrimônio cujo rendimento acima da inflação paga a renda pedida, já sem o imposto (na
 * alíquota final) e sem gastar o principal.
 */
export function wealthForIncome(income: string, plan: Plan, yearlyPct: string): string | null {
  const bps = Number(taxBps(plan.tax, 24));
  const net = Number(afterFee(yearlyPct, plan.feePct)) * (1 - bps / 10000);
  return targetForIncome(income, monthlyRate(realYearlyRate(String(net), plan.inflationPct)));
}
