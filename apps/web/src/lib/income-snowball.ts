/**
 * "Bola de neve": quanto do dinheiro novo de cada ano (compras − vendas) os proventos do
 * mesmo ano cobriram. O app não sabe de onde saiu cada real, então supõe que o provento é o
 * primeiro a ser reaplicado; o que sobra de um ano não passa para o outro. Sai das linhas de
 * `yearByYear`, em centavos.
 */
import { fromCents, percentOf, subtractMoney, toCents } from "./decimal";
import type { YearRow } from "./year-by-year";

export type SnowballYear = {
  year: number;
  partial: boolean;
  income: string;
  /** Parte do dinheiro novo que os proventos cobriram. */
  fromIncome: string;
  /** O resto do dinheiro novo. */
  fromPocket: string;
  /** % do dinheiro novo coberto; `null` no ano em que se vendeu mais do que se comprou. */
  coveredPct: string | null;
  /** Proventos desde o começo até o fim do ano. */
  accumulated: string;
};

/** Do ano mais antigo ao mais recente; vazio se nunca houve provento. */
export function incomeSnowball(rows: YearRow[]): SnowballYear[] {
  const zero = BigInt(0);
  let accumulated = zero;
  const years = [...rows]
    .sort((a, b) => a.year - b.year)
    .map((row): SnowballYear => {
      const income = toCents(row.income);
      accumulated += income;
      const bought = toCents(row.newMoney) > zero ? toCents(row.newMoney) : zero;
      const received = income > zero ? income : zero;
      const fromIncome = fromCents(received < bought ? received : bought);
      return {
        year: row.year,
        partial: row.partial,
        income: row.income,
        fromIncome,
        fromPocket: subtractMoney(fromCents(bought), fromIncome),
        coveredPct: bought > zero ? percentOf(fromIncome, fromCents(bought), 2) : null,
        accumulated: fromCents(accumulated),
      };
    });
  return accumulated > zero ? years : [];
}
