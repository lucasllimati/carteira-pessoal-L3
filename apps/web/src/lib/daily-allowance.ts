/**
 * Quanto dá para gastar por dia até o fim do mês (ideia B1), em reais.
 *
 * Parte do mesmo número de "Sobrou até hoje": receitas menos gastos, com a compra no cartão
 * contando no dia da compra. Por isso pagar a fatura não entra de novo na conta; ela só pesa
 * no aviso de que o dinheiro em conta não cobre o que vence.
 */
import type {
  CardInvoice,
  ContributionMonth,
  FinanceSummary,
  ForecastProjection,
  RecurringOccurrence,
} from "./api";
import { fromCents, subtractMoney, sumMoney, toCents } from "./decimal";
import {
  forecastMonthStatus,
  invoiceRemaining,
  moneyPositions,
  monthResult,
  OWED_CATEGORY,
  type FinanceCategory,
} from "./finance";
import { activeMonths, averageIncome, closedMonths } from "./insights";

export type AllowanceInput = {
  summary: Pick<FinanceSummary, "month" | "accounts" | "trend" | "closed">;
  categories: FinanceCategory[];
  /** Os recorrentes do mês, em qualquer situação. */
  due: RecurringOccurrence[];
  projection: Pick<ForecastProjection, "months" | "occurrences">;
  /** O mês em curso do plano de aporte, em reais; `null` sem plano nem movimento. */
  contribution: Pick<ContributionMonth, "planned" | "done"> | null;
  /** As faturas em reais que vencem neste mês. */
  invoices: Pick<CardInvoice, "total" | "paid">[];
  today: string;
};

export type DailyAllowance = {
  /** Dias até o fim do mês, contando hoje. */
  days: number;
  end: string;
  /** Sobrou até hoje (negativo: faltou). */
  net: string;
  /**
   * O que ainda deve entrar. Com alguma receita nos recorrentes, só ela conta (é o valor que
   * a pessoa informou); sem nenhuma, a média de `months` meses fechados menos o que já entrou.
   */
  income: { source: "recurring" | "average"; amount: string; months: number };
  /** Recorrentes de saída, previsões em aberto e parcelas que ainda não chegaram. */
  fixed: string;
  /** Há alguma conta fixa ou previsão neste mês, mesmo que já paga. */
  hasFixed: boolean;
  /** O aporte do mês: o combinado ou o já feito, o que for maior. */
  contribution: string;
  /** O que sobra depois de tudo (negativo: falta). */
  free: string;
  /** `null` quando não sobra nada. */
  perDay: string | null;
  /** O que há nas contas não cobre o que ainda vence no mês; `null` quando cobre. */
  shortage: { cash: string; bills: string; invoices: string } | null;
};

const positive = (value: string) => toCents(value) > BigInt(0);
const larger = (a: string, b: string) => (toCents(a) >= toCents(b) ? a : b);
const isOut = (item: RecurringOccurrence) => item.amount.startsWith("-");
/** Soma sem o sinal da saída. */
const totalOut = (items: RecurringOccurrence[]) => sumMoney(items.map((i) => i.amount.slice(1)));

function lastDay(month: string): number {
  const [year, number] = month.split("-").map(Number);
  return new Date(Date.UTC(year, number, 0)).getUTCDate();
}

/** `null` quando nenhuma receita entrou nem é esperada: não há conta a fazer. */
export function dailyAllowance(input: AllowanceInput): DailyAllowance | null {
  const { summary, categories, projection, contribution, today } = input;
  const flow = monthResult(summary.trend, summary.month, "BRL");
  const received = flow?.income ?? "0.00";

  // O mesmo recorte do resumo: só reais, sem aporte (entra pelo plano) nem o que é de terceiros.
  const accounts = new Map(summary.accounts.map((a) => [a.id, a]));
  const outside = new Set(
    categories.filter((c) => c.neutral || c.name === OWED_CATEGORY).map((c) => c.id),
  );
  const due = input.due.filter(
    (item) =>
      accounts.get(item.account_id)?.currency === "BRL" &&
      (item.category_id === null || !outside.has(item.category_id)),
  );
  const incoming = due.filter((item) => !isOut(item));
  const outgoing = due.filter(isOut);
  const open = outgoing.filter((item) => item.state === "open");

  const closed = closedMonths(summary.closed, "BRL", summary.month);
  const income: DailyAllowance["income"] =
    incoming.length > 0
      ? {
          source: "recurring",
          amount: sumMoney(incoming.filter((i) => i.state === "open").map((i) => i.amount)),
          months: 0,
        }
      : {
          source: "average",
          amount: larger(subtractMoney(averageIncome(closed) ?? "0.00", received), "0.00"),
          months: activeMonths(closed),
        };
  if (!positive(received) && !positive(income.amount)) return null;

  const forecasts = forecastMonthStatus(projection.occurrences);
  const installments = projection.months[0]?.installments ?? "0.00";
  const fixed = sumMoney([totalOut(open), forecasts.openAmount, installments]);
  const invested = larger(
    larger(contribution?.planned ?? "0.00", contribution?.done ?? "0.00"),
    "0.00",
  );
  const net = flow?.net ?? "0.00";
  const free = subtractMoney(sumMoney([net, income.amount]), sumMoney([fixed, invested]));

  const total = lastDay(summary.month);
  const days = total - Number(today.slice(8, 10)) + 1;
  return {
    days,
    end: `${summary.month}-${total}`,
    net,
    income,
    fixed,
    hasFixed: outgoing.length > 0 || forecasts.total > 0 || positive(installments),
    contribution: invested,
    free,
    // Para baixo: a soma dos dias nunca passa do que sobra.
    perDay: positive(free) ? fromCents(toCents(free) / BigInt(days)) : null,
    shortage: cashShortage(input, open, income.amount),
  };
}

/** Só o que sai das contas neste mês: o recorrente que cai no cartão vem na próxima fatura. */
function cashShortage(
  { summary, invoices }: AllowanceInput,
  open: RecurringOccurrence[],
  expected: string,
): DailyAllowance["shortage"] {
  const kinds = new Map(summary.accounts.map((a) => [a.id, a.kind]));
  const cash = moneyPositions(summary.accounts).find((p) => p.currency === "BRL")?.cash ?? "0.00";
  const bills = totalOut(open.filter((item) => kinds.get(item.account_id) !== "credit_card"));
  const cards = sumMoney(invoices.map((i) => invoiceRemaining(i.total, i.paid)));
  const missing = subtractMoney(sumMoney([bills, cards]), sumMoney([cash, expected]));
  return positive(missing) ? { cash, bills, invoices: cards } : null;
}
