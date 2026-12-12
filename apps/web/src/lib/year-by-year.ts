/**
 * Tabela "Ano a ano" (plano 2026-12-11, 8.3): para cada ano da série de valor, o valor a
 * mercado no início e no fim e a ponte "início + dinheiro novo + valorização = fim", com
 * os proventos que caíram em dinheiro no ano e o ganho (valorização + proventos). Tudo
 * vem da mesma série (`/portfolio/value-history`), então respeita o filtro de classe.
 * Dinheiro em centavos (`decimal.ts`); a mesma conta do relatório anual.
 */
import { subtractMoney, sumMoney } from "./decimal";

type Point = { date: string; market_value: string; contributed: string; income: string };

export type YearRow = {
  year: number;
  /** O ano de hoje: vai só até a data mais recente. */
  partial: boolean;
  start: string;
  newMoney: string;
  /** Fim − início − dinheiro novo: preço dos ativos e resultado das vendas. */
  result: string;
  /** Proventos recebidos no ano (não ficam no valor de mercado). */
  income: string;
  /** Valorização + proventos. */
  gain: string;
  end: string;
  endDate: string;
};

/** Linhas do ano mais recente ao mais antigo; o primeiro ano começa do zero. */
export function yearByYear(points: Point[], today: string): YearRow[] {
  const lastOfYear = new Map<number, Point>();
  for (const point of points) lastOfYear.set(Number(point.date.slice(0, 4)), point);
  const years = [...lastOfYear.keys()].sort((a, b) => a - b);
  const rows: YearRow[] = [];
  let before: Point | null = null;
  for (const year of years) {
    const end = lastOfYear.get(year) as Point;
    const start = before?.market_value ?? "0.00";
    const newMoney = subtractMoney(end.contributed, before?.contributed ?? "0.00");
    const result = subtractMoney(subtractMoney(end.market_value, start), newMoney);
    const income = subtractMoney(end.income, before?.income ?? "0.00");
    rows.push({
      year,
      partial: year === Number(today.slice(0, 4)) && today < `${year}-12-31`,
      start,
      newMoney,
      result,
      income,
      gain: sumMoney([result, income]),
      end: end.market_value,
      endDate: end.date,
    });
    before = end;
  }
  return rows.reverse();
}
