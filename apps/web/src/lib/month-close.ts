/**
 * Fechamento do mês (plano 2026-11-30, fase 6): o que aconteceu num mês, em reais, a
 * partir do que a API já entrega (aportes por mês, proventos e a série de Finanças).
 * Contas em centavos (`decimal.ts`).
 */
import { percentOf, subtractMoney, sumMoney } from "./decimal";
import { shiftMonth, type FinanceMonthFlow } from "./finance";
import type { CurrencyCode } from "./format";

type Flow = {
  month: string;
  currency: CurrencyCode;
  bought: string;
  sold: string;
  invested: string;
};
type Income = {
  pay_date: string;
  ticker: string;
  amount: string;
  currency: CurrencyCode;
  /** `auto` = estimado do anúncio, ainda sem o valor do extrato. */
  source?: string;
};

type Contribution = { done: string; stocks: string; holdings: string };

export type MonthClose = {
  bought: string;
  sold: string;
  /**
   * Aporte do mês, o mesmo do plano de aporte (`ContributionMonth`): bolsa e renda fixa,
   * entradas menos saídas, sem a reserva. `null` enquanto não chega.
   */
  contribution: Contribution | null;
  /** Valor aplicado no fim do mês (custo das posições). */
  invested: string | null;
  income: string;
  /** Parte de `income` que é só estimativa. */
  estimated: string;
  /** O mês ainda corre: os números vão até hoje, sem comparação nem taxa. */
  partial: boolean;
  /** O mês anterior em Finanças e proventos; `null` sem a série dele ou com o mês em curso. */
  before: { earned: string; spent: string; income: string } | null;
  incomeByTicker: { ticker: string; amount: string }[];
  /** Finanças: `null` sem a série do mês. */
  earned: string | null;
  spent: string | null;
  leftover: string | null;
  /** % do que entrou que sobrou; `null` com o mês em curso. */
  savingsRate: string | null;
  /** % da sobra que virou aporte; `null` com o mês em curso. */
  investedOfLeftover: string | null;
};

const ZERO = /^-?0(\.0+)?$/;

function sign(value: string): number {
  return ZERO.test(value) ? 0 : value.startsWith("-") ? -1 : 1;
}

function isPositive(value: string): boolean {
  return sign(value) > 0;
}

export function monthClose(input: {
  month: string;
  /** AAAA-MM-DD: provento com pagamento depois de hoje ainda não foi recebido. */
  today: string;
  history: Flow[];
  contribution: Contribution | null;
  income: Income[];
  trend: FinanceMonthFlow[];
}): MonthClose {
  const flow = input.history.find((f) => f.month === input.month && f.currency === "BRL");
  const bought = flow?.bought ?? "0.00";
  const sold = flow?.sold ?? "0.00";
  const { contribution } = input;
  // Mês parcial contra mês cheio engana (o aluguel ainda não saiu, o salário já entrou).
  const partial = input.month >= input.today.slice(0, 7);
  const received = (month: string) =>
    input.income.filter(
      (e) =>
        e.currency === "BRL" && e.pay_date.startsWith(`${month}-`) && e.pay_date <= input.today,
    );
  const paid = received(input.month);
  const previous = shiftMonth(input.month, -1);
  const last = input.trend.find((f) => f.month === previous && f.currency === "BRL");
  const byTicker = new Map<string, string[]>();
  for (const e of paid) byTicker.set(e.ticker, [...(byTicker.get(e.ticker) ?? []), e.amount]);
  const incomeByTicker = [...byTicker.entries()]
    .map(([ticker, amounts]) => ({ ticker, amount: sumMoney(amounts) }))
    .sort((a, b) => sign(subtractMoney(b.amount, a.amount)));
  const found = input.trend.find((f) => f.month === input.month && f.currency === "BRL");
  // A série traz zero em todo mês sem extrato: sem entrada nem saída, não há o que fechar.
  const finance = found && !(ZERO.test(found.income) && ZERO.test(found.expense)) ? found : null;
  const leftover = finance ? subtractMoney(finance.income, finance.expense) : null;
  const positiveLeftover = leftover !== null && !leftover.startsWith("-") && !ZERO.test(leftover);
  return {
    bought,
    sold,
    contribution,
    invested: flow?.invested ?? null,
    income: sumMoney(paid.map((e) => e.amount)),
    estimated: sumMoney(paid.filter((e) => e.source === "auto").map((e) => e.amount)),
    partial,
    before:
      last && !partial
        ? {
            earned: last.income,
            spent: last.expense,
            income: sumMoney(received(previous).map((e) => e.amount)),
          }
        : null,
    incomeByTicker,
    earned: finance?.income ?? null,
    spent: finance?.expense ?? null,
    leftover,
    savingsRate:
      !partial && finance && !ZERO.test(finance.income) && leftover !== null
        ? percentOf(leftover, finance.income)
        : null,
    // Só quando sobrou e entrou dinheiro nos investimentos: se saiu mais do que entrou, não há "%".
    investedOfLeftover:
      !partial &&
      positiveLeftover &&
      leftover !== null &&
      contribution &&
      isPositive(contribution.done)
        ? percentOf(contribution.done, leftover)
        : null,
  };
}

type Spent = { key: string; label: string; total: string };

/** O que mudou por categoria em relação ao mês anterior, do maior para o menor salto. */
export function categoryChanges(now: Spent[], before: Spent[]) {
  const old = new Map(before.map((item) => [item.key, item]));
  const keys = new Map([...before, ...now].map((item) => [item.key, item.label]));
  const current = new Map(now.map((item) => [item.key, item.total]));
  const size = (value: string) => (value.startsWith("-") ? value.slice(1) : value);
  return [...keys]
    .map(([key, label]) => {
      const has = current.get(key) ?? "0.00";
      const had = old.get(key)?.total ?? "0.00";
      return { key, label, now: has, before: had, diff: subtractMoney(has, had) };
    })
    .filter((item) => !ZERO.test(item.diff))
    .sort((a, b) => sign(subtractMoney(size(b.diff), size(a.diff))));
}

/**
 * O mês em frases simples, para ler sem olhar tabela. Só diz o que os números sustentam:
 * sem a série de Finanças não fala de gasto, sem movimento nos investimentos não fala de aporte.
 * `money` formata (e esconde, se for o caso) cada valor.
 */
export function monthSentences(close: MonthClose, money: (value: string) => string): string[] {
  const out: string[] = [];
  if (close.earned !== null && close.spent !== null && close.leftover !== null) {
    const rate =
      close.savingsRate !== null && sign(close.leftover) > 0
        ? ` (${close.savingsRate.replace(".", ",")}% do que entrou)`
        : "";
    out.push(
      sign(close.leftover) < 0
        ? `Entrou ${money(close.earned)} e saiu ${money(close.spent)}: faltou ${money(close.leftover.slice(1))}.`
        : `Entrou ${money(close.earned)} e saiu ${money(close.spent)}: sobrou ${money(close.leftover)}${rate}.`,
    );
    if (close.before) {
      const diff = subtractMoney(close.spent, close.before.spent);
      if (sign(diff) !== 0)
        out.push(
          `Você gastou ${money(sign(diff) > 0 ? diff : diff.slice(1))} ${
            sign(diff) > 0 ? "a mais" : "a menos"
          } do que no mês anterior.`,
        );
    }
  }
  const done = close.contribution?.done ?? "0.00";
  if (sign(done) > 0)
    out.push(`Você colocou ${money(done)} nos investimentos, já descontados vendas e resgates.`);
  else if (sign(done) < 0)
    out.push(`Você tirou ${money(done.slice(1))} a mais do que colocou nos investimentos.`);
  if (sign(close.income) > 0)
    out.push(
      `Os proventos pagaram ${money(close.income)}${
        sign(close.estimated) > 0
          ? `, dos quais ${money(close.estimated)} ainda são estimativa`
          : ""
      }.`,
    );
  return out;
}

/**
 * % dos gastos do mês sem categoria (as barras de `categoryBars`, já sem "Para terceiros");
 * `null` sem gasto nenhum.
 */
export function uncategorizedShare(bars: { key: string; total: string }[]): string | null {
  const none = bars.filter((bar) => bar.key === "none").map((bar) => bar.total);
  return percentOf(sumMoney(none), sumMoney(bars.map((bar) => bar.total)));
}

/** Nos 10 primeiros dias do mês, o mês passado a fechar (AAAA-MM); depois, `null`. */
export function closeReminder(today: string): string | null {
  return Number(today.slice(8, 10)) <= 10 ? shiftMonth(today.slice(0, 7), -1) : null;
}
