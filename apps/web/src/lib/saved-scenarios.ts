/** Cenário guardado do simulador: dos campos digitados à API, de volta, e o resumo para comparar. */
import type { ScenarioInputs } from "./api";
import { parseDecimalInput } from "./forms";
import { reachedMonth, runPlan } from "./scenario";
import { readSimulator, type SimulatorFields } from "./simulator-form";

const number = (text: string, places: number) => parseDecimalInput(text, places) ?? "0";
const typed = (value: string) => value.replace(".", ",");

/** Só para campos já conferidos por `readSimulator` (sem erro). */
export function toInputs(fields: SimulatorFields): ScenarioInputs {
  const withdraw = number(fields.withdraw, 2);
  return {
    goal: fields.goal,
    start: number(fields.start, 2),
    monthly: number(fields.monthly, 2),
    target: number(fields.target, 2),
    years: Number(fields.years),
    rate_kind: fields.rateKind,
    low: number(fields.low, 4),
    base: number(fields.base, 4),
    high: number(fields.high, 4),
    inflation: number(fields.inflation, 4),
    raise_pct: number(fields.raise, 4),
    fee: number(fields.fee, 4),
    tax: fields.tax,
    withdraw,
    withdraw_year: Number(withdraw) > 0 ? Number(fields.withdrawYear) : null,
    keep_investing: fields.keepInvesting,
    volatility: number(fields.volatility, 4),
    one_offs: fields.oneOffs.map((item) => ({
      kind: item.kind,
      year: Number(item.year),
      amount: number(item.amount, 2),
    })),
  };
}

export function toFields(inputs: ScenarioInputs): SimulatorFields {
  return {
    goal: inputs.goal,
    start: typed(inputs.start),
    monthly: typed(inputs.monthly),
    target: typed(inputs.target),
    years: String(inputs.years),
    rateKind: inputs.rate_kind,
    low: typed(inputs.low),
    base: typed(inputs.base),
    high: typed(inputs.high),
    inflation: typed(inputs.inflation),
    raise: typed(inputs.raise_pct),
    fee: typed(inputs.fee),
    tax: inputs.tax,
    withdraw: Number(inputs.withdraw) > 0 ? typed(inputs.withdraw) : "",
    withdrawYear: inputs.withdraw_year === null ? "" : String(inputs.withdraw_year),
    keepInvesting: inputs.keep_investing,
    volatility: typed(inputs.volatility),
    oneOffs: inputs.one_offs.map((item, index) => ({
      id: index + 1,
      kind: item.kind,
      year: String(item.year),
      amount: typed(item.amount),
    })),
  };
}

export type ScenarioSummary = {
  monthly: string;
  years: number;
  rate: string;
  /** Saldo no fim do prazo, sem o imposto, em valores de hoje, no cenário base. */
  final: string;
  /** Mês em que chega à meta; `null` = não chega no prazo. */
  reached: number | null;
};

/** O cenário base em uma linha; `null` quando depende do CDI e ele não veio. */
export function summarize(fields: SimulatorFields, cdi: string | null): ScenarioSummary | null {
  if (fields.rateKind === "cdi" && cdi === null) return null;
  const { input } = readSimulator(fields, cdi);
  if (input === null) return null;
  const result = runPlan(input.plan, input.rates.base);
  const base = fields.base.trim() === "" ? "0" : fields.base;
  return {
    monthly: input.plan.monthly,
    years: input.plan.months / 12,
    rate: { yearly: `${base}% ao ano`, cdi: `${base}% do CDI`, ipca: `IPCA + ${base}%` }[
      fields.rateKind
    ],
    final: result.points[result.points.length - 1].real,
    reached: input.target === null ? null : reachedMonth(result, input.target),
  };
}
