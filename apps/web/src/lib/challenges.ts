/**
 * Desafios do mês (Finanças, ideia B9): gastar menos do que o costume numa categoria. Não há
 * registro próprio: um desafio é o orçamento "Só em <mês>" abaixo do gasto de costume, então o
 * limite maior de dezembro (mais Presentes) não vira desafio.
 */
import type { BudgetLine, SpendingHistory } from "./api";
import { divideMoney, percentOf, percentOfMoney, subtractMoney, sumMoney } from "./decimal";
import { isNegative, toChartNumber } from "./format";

/** Meses antes do escolhido que formam o costume. */
export const USUAL_MONTHS = 3;

export type Challenge = {
  categoryId: string;
  limit: string;
  spent: string;
  usual: string;
  /** Quanto o limite fica abaixo do costume, em % inteira. */
  cut: string;
  /** O que ainda cabe no limite; zero quando passou. */
  left: string;
  /** Quanto passou do limite; `null` se não passou. */
  over: string | null;
};

/** Gasto médio por categoria nos 3 meses antes de `month`, só dos meses com algum gasto. */
export function usualSpending(history: SpendingHistory, month: string): Map<string, string> {
  const before = history.months
    .map((m, index) => ({ m, index }))
    .filter(({ m }) => m < month)
    .slice(-USUAL_MONTHS)
    .filter(({ index }) => history.rows.some((r) => toChartNumber(r.values[index]) > 0));
  const usual = new Map<string, string>();
  if (before.length === 0) return usual;
  for (const row of history.rows) {
    if (row.category_id === null) continue;
    const average = divideMoney(
      sumMoney(before.map(({ index }) => row.values[index])),
      before.length,
    );
    if (toChartNumber(average) > 0) usual.set(row.category_id, average);
  }
  return usual;
}

const below = (a: string, b: string) => isNegative(subtractMoney(a, b));

export function monthChallenges(lines: BudgetLine[], usual: Map<string, string>): Challenge[] {
  return lines.flatMap((line) => {
    const habit = usual.get(line.category_id);
    if (!line.month_only || line.budget === null || !habit || !below(line.budget, habit)) return [];
    const left = subtractMoney(line.budget, line.spent);
    return [
      {
        categoryId: line.category_id,
        limit: line.budget,
        spent: line.spent,
        usual: habit,
        cut: percentOf(subtractMoney(habit, line.budget), habit, 0) ?? "0",
        left: isNegative(left) ? "0.00" : left,
        over: isNegative(left) ? subtractMoney("0.00", left) : null,
      },
    ];
  });
}

/** O limite de quem quer gastar `cut`% menos do que o costume. */
export function challengeLimit(usual: string, cut: number): string {
  return percentOfMoney(usual, (100 - cut) * 100);
}

/**
 * Categorias que podem virar desafio, da que mais gasta para a que menos. Fica de fora a que já
 * tem um valor só deste mês: o desafio passaria por cima dele.
 */
export function challengeOptions(
  lines: BudgetLine[],
  usual: Map<string, string>,
): { categoryId: string; usual: string; budget: string | null }[] {
  const byId = new Map(lines.map((l) => [l.category_id, l]));
  return [...usual]
    .filter(([id]) => !byId.get(id)?.month_only)
    .map(([categoryId, value]) => ({
      categoryId,
      usual: value,
      budget: byId.get(categoryId)?.budget ?? null,
    }))
    .sort((a, b) => toChartNumber(b.usual) - toChartNumber(a.usual));
}

/** Dias até o fim do mês de `today` (AAAA-MM-DD), com hoje. */
export function daysLeft(today: string): number {
  const [year, month, day] = today.split("-").map(Number);
  return new Date(Date.UTC(year, month, 0)).getUTCDate() - day + 1;
}
