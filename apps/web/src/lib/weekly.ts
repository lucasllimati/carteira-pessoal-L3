/**
 * Resumo da semana: os últimos 7 dias em palavras e os proventos que caíram neles, a
 * partir do resultado por ativo (`GET /portfolio/contributions?since=`).
 */
import { addDays } from "./agenda";
import type { DayFlow } from "./api";
import { divideMoney, sumMoney, toCents } from "./decimal";
import { type CurrencyCode, formatMoney } from "./format";
import { count } from "./plural";
import type { ContributionRow } from "./result-sources";

/** O resultado conta do fim deste dia até agora. */
export const weekStart = (today: string) => addDays(today, -7);

const USUAL_WEEKS = 4;
const usualStart = (today: string) => addDays(weekStart(today), -7 * USUAL_WEEKS);

/** Os meses que a conta da semana precisa ler. */
export const weekMonths = (today: string) => [
  ...new Set([usualStart(today), addDays(today, -21), today].map((day) => day.slice(0, 7))),
];

/**
 * O dinheiro do dia a dia dos últimos 7 dias. `usual`: o gasto médio por semana nas quatro
 * anteriores; `null` se em alguma delas não houve gasto (a média diria menos do que é).
 */
export function weekMoney(days: DayFlow[], today: string) {
  const week = (back: number) => {
    const end = addDays(today, -7 * back);
    return days.filter((d) => d.day > addDays(end, -7) && d.day <= end);
  };
  const now = week(0);
  const before = Array.from({ length: USUAL_WEEKS }, (_, i) =>
    sumMoney(week(i + 1).map((d) => d.expense)),
  );
  return {
    income: sumMoney(now.map((d) => d.income)),
    expense: sumMoney(now.map((d) => d.expense)),
    usual: before.every((value) => toCents(value) > BigInt(0))
      ? divideMoney(sumMoney(before), USUAL_WEEKS)
      : null,
  };
}

/** Proventos da semana por ativo, do maior para o menor (por código com valores ocultos). */
export function weekIncome(assets: ContributionRow[], hidden = false) {
  const items = assets
    .filter((a) => toCents(a.income) > BigInt(0))
    .map((a) => ({ ticker: a.ticker, amount: a.income }))
    .sort((a, b) => {
      const diff = toCents(b.amount) - toCents(a.amount);
      return hidden || diff === BigInt(0)
        ? a.ticker.localeCompare(b.ticker)
        : diff > BigInt(0)
          ? 1
          : -1;
    });
  return { total: sumMoney(items.map((i) => i.amount)), items };
}

/**
 * A frase do topo. Sem cotações não há ganho (o valor seria o custo): fala só dos
 * proventos. Com valores ocultos, sem números.
 */
export function weekStory(input: {
  assets: ContributionRow[];
  currency: CurrencyCode;
  quotes: boolean;
  belowCeiling: number;
  hidden: boolean;
  /** Só uma classe: a frase não fala da carteira inteira. */
  oneClass?: boolean;
}): string | null {
  const { assets, currency, quotes, belowCeiling, hidden } = input;
  const what = input.oneClass ? "essa classe" : "sua carteira na bolsa";
  if (assets.length === 0) return null;
  const money = (amount: string) => (hidden ? "" : ` ${formatMoney(amount, currency)}`);
  const income = weekIncome(assets).total;
  const hasIncome = toCents(income) > BigInt(0);
  const received = hidden ? "proventos" : `${formatMoney(income, currency)} de proventos`;
  const parts: string[] = [];
  if (quotes) {
    const gain = sumMoney(assets.map((a) => a.gain));
    const cents = toCents(gain);
    parts.push(
      cents === BigInt(0)
        ? `${what} ficou estável`
        : `${what} ${cents > BigInt(0) ? "ganhou" : "perdeu"}${money(gain.replace("-", ""))}`,
    );
    if (hasIncome) parts[0] += `, já com ${received}`;
  } else if (hasIncome) {
    parts.push(`você recebeu ${received}`);
  } else {
    parts.push("não caiu nenhum provento");
  }
  if (quotes && belowCeiling > 0) {
    parts.push(
      hidden
        ? "há ativos no preço teto ou abaixo"
        : `${count(belowCeiling, "ativo está", "ativos estão")} no preço teto ou abaixo`,
    );
  }
  return `Nos últimos 7 dias, ${parts.join("; ")}.`;
}
