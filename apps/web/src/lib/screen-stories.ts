/**
 * Frase-resumo de Finanças, Patrimônio, Renda fixa e Imposto (plano 2026-12-11, 8.2):
 * conta o principal com o que a tela já carregou, sem conta nova. `null` quando não há o
 * que contar. Com "ocultar valores" a frase perde os números; onde o sentido dela já
 * entregaria o valor escondido (gastou mais, cresceu), ela some.
 */
import type { FinanceSummary, Holding, NetWorthPoint, TaxMonth } from "./api";
import { compareDecimal } from "./analysis";
import { TO_CHECK } from "./cost-gaps";
import { subtractMoney, sumMoney } from "./decimal";
import {
  categoryBars,
  moneyPositions,
  monthResult,
  topSpending,
  type FinanceCategory,
} from "./finance";
import { formatDate, formatMoney, formatMonthLong, isNegative } from "./format";
import { averageExpense, closedMonths } from "./insights";
import { lateSources, netWorthChange } from "./net-worth-history";
import { darfsByStatus } from "./tax";

const positive = (value: string) => compareDecimal(value, "0") > 0;
const unsigned = (value: string) => value.replace(/^-/, "");

/** Quanto saiu no mês contra a média e a categoria que mais pesou, na moeda principal. */
export function financeStory(
  summary: Pick<FinanceSummary, "month" | "accounts" | "totals" | "trend" | "closed">,
  categories: FinanceCategory[],
  thisMonth: string,
  hidden: boolean,
): string | null {
  const currency = moneyPositions(summary.accounts)[0]?.currency;
  if (hidden || !currency) return null;
  const money = (value: string) => formatMoney(value, currency);
  const result = monthResult(summary.trend, summary.month, currency);
  if (!result || !positive(result.expense)) return null;
  const current = summary.month === thisMonth;
  let text = current
    ? `Este mês você gastou ${money(result.expense)} até agora`
    : `Em ${formatMonthLong(summary.month)} você gastou ${money(result.expense)}`;
  const average = averageExpense(closedMonths(summary.closed, currency, summary.month));
  if (average !== null) {
    const vs = compareDecimal(result.expense, average);
    // O mês em curso ainda não acabou: só dá para dizer que já passou da média.
    if (current) text += vs > 0 ? ", já acima da média" : "; a média";
    else text += `, ${vs > 0 ? "acima da" : vs < 0 ? "abaixo da" : "igual à"} média`;
    text +=
      current && vs <= 0
        ? ` dos meses fechados é ${money(average)}`
        : ` dos meses anteriores (${money(average)})`;
  }
  const [top] = topSpending(categoryBars(summary.totals, categories, "expense", currency), 1);
  if (top) text += `. O que mais pesou foi ${top.label}: ${money(top.total)}`;
  return `${text}.`;
}

const PARTS = [
  ["invested", "ações e fundos"],
  ["holdings", "renda fixa e outros"],
  ["accounts", "contas"],
  ["cards", "cartões"],
] as const;

/**
 * Quanto o patrimônio (pelo custo, em reais) mudou no mês e a parte que mais mudou. O
 * período fica só no cartão: venda cujo dinheiro não foi para uma conta cadastrada parece
 * perda, e ali há a ressalva.
 */
export function netWorthStory(points: NetWorthPoint[], hidden: boolean): string | null {
  const change = netWorthChange(points);
  if (hidden || !change) return null;
  const money = (value: string) => formatMoney(unsigned(value), "BRL");
  const moved = (value: string) => (isNegative(value) ? "diminuiu" : "cresceu");
  const same = compareDecimal(change.month, "0") === 0;
  const last = points[points.length - 1];
  const before = points[points.length - 2];
  let text = same
    ? "Pelo custo, seu patrimônio em reais não mudou este mês"
    : `Pelo custo, seu patrimônio em reais ${moved(change.month)} ${money(change.month)} este mês`;
  if (!same) {
    const [main] = PARTS.map(([key, label]) => ({
      label,
      delta: subtractMoney(last[key], before[key]),
    })).sort((a, b) => compareDecimal(unsigned(b.delta), unsigned(a.delta)));
    const sign = isNegative(main.delta) ? "−" : "+";
    text += `; a maior mudança foi em ${main.label} (${sign}${money(main.delta)})`;
    if (lateSources(points).some((s) => s.label === main.label && s.month === last.month)) {
      text += ", que entrou no histórico agora";
    }
  }
  return `${text}.`;
}

/** O total aplicado (com a reserva), quanto rendeu e o próximo vencimento, na moeda principal. */
export function fixedIncomeStory(
  holdings: Holding[],
  today: string,
  hidden: boolean,
): string | null {
  const open = holdings.filter((h) => !h.closed);
  const currency = open.some((h) => h.currency === "BRL") ? "BRL" : open[0]?.currency;
  if (!currency) return null;
  const mine = open.filter((h) => h.currency === currency);
  const money = (value: string) => formatMoney(unsigned(value), currency);
  const count = `${mine.length} ${mine.length === 1 ? "investimento" : "investimentos"}`;
  const reserve = mine.some((h) => h.is_emergency_reserve) ? ", contando a reserva" : "";
  const total = sumMoney(mine.map((h) => h.current_value));
  let text = hidden
    ? `Você tem ${count} aqui${reserve}`
    : `Você tem ${money(total)} em ${count}${reserve}`;
  const gain = sumMoney(mine.map((h) => h.yield_amount));
  // Resgate sem a aplicação: o rendimento é desconhecido, então a soma também.
  if (!hidden && !mine.some((h) => h.incomplete) && compareDecimal(gain, "0") !== 0) {
    text += isNegative(gain)
      ? `, ${money(gain)} abaixo do que foi aplicado`
      : `, com ${money(gain)} de rendimento até o último saldo`;
  }
  const [next] = mine
    .filter((h) => h.maturity_date !== null && h.maturity_date >= today)
    .sort((a, b) => (a.maturity_date as string).localeCompare(b.maturity_date as string));
  if (next) {
    text += `. O próximo a vencer é ${next.name}, em ${formatDate(next.maturity_date as string)}`;
  }
  return `${text}.`;
}

/** DARF vencido, DARF a pagar ou nada a pagar; `null` sem nenhum mês com venda. */
export function taxStory(months: TaxMonth[], today: string, hidden: boolean): string | null {
  if (months.length === 0) return null;
  const { upcoming, past } = darfsByStatus(months, today);
  const parts: string[] = [];
  const total = (list: TaxMonth[]) => formatMoney(sumMoney(list.map((m) => m.darf)), "BRL");
  const mark = (list: TaxMonth[]) => {
    const words = [
      ...(list.some((m) => m.estimated) ? ["estimado"] : []),
      ...(list.some((m) => m.uncertain) ? [TO_CHECK] : []),
    ];
    return words.length > 0 ? ` (${words.join(", ")})` : "";
  };
  if (past.length > 0) {
    const amount = hidden ? "" : `, ${total(past)}${mark(past)} sem multa e juros`;
    parts.push(
      past.length === 1
        ? `o DARF de ${formatMonthLong(past[0].month)} venceu sem pagamento informado${amount}`
        : `${past.length} DARFs venceram sem pagamento informado${amount}`,
    );
  }
  if (upcoming.length > 0) {
    const [next] = upcoming;
    const amount = hidden ? "" : ` de ${total([next])}${mark([next])}`;
    parts.push(`há um DARF${amount} a pagar até ${formatDate(next.due_date as string)}`);
  }
  if (parts.length === 0) return "Nenhum DARF a pagar pelos seus lançamentos.";
  const text = `${parts.join("; ")}.`;
  return text.charAt(0).toUpperCase() + text.slice(1);
}
