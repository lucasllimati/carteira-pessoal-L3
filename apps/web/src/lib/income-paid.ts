/** O que entrou na conta de cada ativo na análise de proventos: mês a mês, total e por cota. */
import type { IncomeEventItem } from "./api";
import { sumMoney } from "./decimal";
import { fromUnits, toUnits } from "./income-history";

export type PaidMonth = {
  month: string;
  amount: string;
  /** Por cota, líquido e em cotas de hoje; `null` quando não se sabe quantas cotas havia. */
  unit: string | null;
  /** Parte do mês ainda é estimativa: nenhum extrato confirmou. */
  estimated: boolean;
};
type UnitMonth = { month: string; unit: string };
export type PaidAsset = {
  /** Só os meses com provento, do mais novo para o mais antigo. */
  months: PaidMonth[];
  /** Média, menor e maior por cota dos meses em que ela é conhecida. */
  unit: { count: number; average: string; min: UnitMonth; max: UnitMonth } | null;
};
export type PaidFilters = { start: string; end: string; kinds: string[]; codes: string[] };

/**
 * Os pagamentos já recebidos do período, por ativo. `mainOf`: o ativo em que cada código conta.
 * O recibo de subscrição junto do principal soma no valor, mas não no por cota: a cota é outra.
 */
export function paidByAsset(
  events: readonly IncomeEventItem[],
  { start, end, kinds, codes }: PaidFilters,
  mainOf: (code: string) => string,
  today: string,
): Map<string, PaidAsset> {
  const kept = events.filter(({ pay_date, kind, ticker }) => {
    const month = pay_date.slice(0, 7);
    return (
      pay_date <= today &&
      month >= start &&
      month <= end &&
      (kinds.length === 0 || kinds.includes(kind)) &&
      (codes.length === 0 || codes.includes(ticker))
    );
  });
  return new Map(
    [...Map.groupBy(kept, (event) => mainOf(event.ticker))].map(([asset, mine]) => {
      const months = [...Map.groupBy(mine, (event) => event.pay_date.slice(0, 7))]
        .map(([month, paid]) => ({
          month,
          amount: sumMoney(paid.map((event) => event.amount)),
          unit: unitOf(paid.filter((event) => event.ticker === asset)),
          estimated: paid.some((event) => event.source === "auto"),
        }))
        .sort((a, b) => b.month.localeCompare(a.month));
      return [asset, { months, unit: unitStats(months) }];
    }),
  );
}

/** Dividendo e JCP do mesmo mês se somam; faltando as cotas de um deles, não há conta. */
function unitOf(paid: readonly IncomeEventItem[]): string | null {
  let sum = BigInt(0);
  for (const { per_unit } of paid) {
    if (per_unit === null) return null;
    sum += toUnits(per_unit);
  }
  return paid.length === 0 ? null : fromUnits(sum);
}

function unitStats(months: readonly PaidMonth[]): PaidAsset["unit"] {
  const known = months.flatMap(({ month, unit }) => (unit === null ? [] : [{ month, unit }]));
  if (known.length === 0) return null;
  const sum = known.reduce((total, item) => total + toUnits(item.unit), BigInt(0));
  const pick = (better: (a: bigint, b: bigint) => boolean) =>
    known.reduce((best, item) => (better(toUnits(item.unit), toUnits(best.unit)) ? item : best));
  return {
    count: known.length,
    average: fromUnits(sum / BigInt(known.length)),
    min: pick((a, b) => a < b),
    max: pick((a, b) => a > b),
  };
}
