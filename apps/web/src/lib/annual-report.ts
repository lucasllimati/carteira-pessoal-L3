/**
 * Relatório anual do investidor (plano 2026-12-11, 8.2): o ano em reais, a partir do que
 * a API já entrega. Valor a mercado no início e no fim do ano e a ponte "início +
 * dinheiro novo + valorização = fim" (série de valor), o ganho do ano (valorização +
 * proventos), compras e vendas (`/portfolio/history`), a rentabilidade do ano contra o
 * CDI (`/portfolio/returns`),
 * proventos recebidos por ativo (`/income`) e o DARF do ano (`/tax/monthly`). Dinheiro
 * em centavos (`decimal.ts`).
 */
import { divideMoney, subtractMoney, sumMoney } from "./decimal";

type Point = { date: string; market_value: string; invested: string; contributed: string };
type Flow = { month: string; currency: string; bought: string; sold: string };
type Income = { pay_date: string; ticker: string; amount: string; currency: string };
type TaxMonth = {
  month: string;
  darf: string;
  payment?: { total: string } | null;
  /** Falta o custo de uma venda, e o imposto pode mudar. */
  uncertain?: boolean;
};
type YearReturn = { year: number; portfolio: string; cdi: string | null };

export type YearEnd = { date: string; market: string; invested: string };

export type AnnualReport = {
  year: number;
  /** O ano ainda não acabou: os números vão até hoje. */
  partial: boolean;
  start: YearEnd | null;
  end: YearEnd | null;
  /** Compras com custos menos o que as vendas devolveram no ano (`null` sem a série). */
  newMoney: string | null;
  /** Fim − início − dinheiro novo: o que o mercado acrescentou (valorização e vendas). */
  result: string | null;
  /**
   * Valorização + proventos recebidos no ano: o provento cai em dinheiro e não fica no
   * valor de mercado. É o ganho do ano em reais da página (o `gain` de `/portfolio/
   * returns` começa no primeiro fechamento e não conta a diferença para o custo).
   */
  gain: string | null;
  bought: string;
  sold: string;
  returns: { pct: string; cdi: string | null } | null;
  income: string;
  /** Os do ano anterior, até o mesmo dia; `null` sem nenhum. */
  incomeBefore: string | null;
  /** Média por mês fechado do ano; `null` em janeiro. */
  incomeByMonth: string | null;
  incomeByTicker: { ticker: string; amount: string }[];
  darf: string;
  darfPaid: string;
  darfMonths: number;
  /** Algum mês do ano tem o imposto a conferir (venda com o custo incompleto). */
  darfUncertain: boolean;
};

function lastUpTo(points: Point[], day: string): Point | null {
  let found: Point | null = null;
  for (const point of points) {
    if (point.date <= day) found = point;
    else break;
  }
  return found;
}

/** Anos com algum movimento (na bolsa ou na lista dada), do mais recente ao mais antigo. */
export function reportYears(history: { month: string }[], today: string): number[] {
  const years = new Set(history.map((flow) => Number(flow.month.slice(0, 4))));
  years.add(Number(today.slice(0, 4)));
  return [...years].sort((a, b) => b - a);
}

export function annualReport(input: {
  year: number;
  today: string;
  points: Point[];
  history: Flow[];
  income: Income[];
  tax: TaxMonth[];
  returns: YearReturn[];
}): AnnualReport {
  const { year, today } = input;
  const prefix = String(year);
  const partial = today < `${year}-12-31`;
  const lastDay = partial ? today : `${year}-12-31`;
  const before = lastUpTo(input.points, `${year - 1}-12-31`);
  const after = lastUpTo(input.points, lastDay);
  const endPoint = after && after.date.startsWith(prefix) ? after : null;
  const startPoint = endPoint ? before : null;
  const flows = input.history.filter((f) => f.currency === "BRL" && f.month.startsWith(prefix));
  const received = input.income.filter(
    (e) => e.currency === "BRL" && e.pay_date.startsWith(prefix) && e.pay_date <= today,
  );
  const byTicker = new Map<string, string[]>();
  for (const event of received) {
    byTicker.set(event.ticker, [...(byTicker.get(event.ticker) ?? []), event.amount]);
  }
  const months = input.tax.filter((m) => m.month.startsWith(prefix));
  const yearReturn = input.returns.find((r) => r.year === year) ?? null;
  const newMoney = endPoint
    ? subtractMoney(endPoint.contributed, startPoint?.contributed ?? "0.00")
    : null;
  const result =
    endPoint && newMoney !== null
      ? subtractMoney(
          subtractMoney(endPoint.market_value, startPoint?.market_value ?? "0.00"),
          newMoney,
        )
      : null;
  const income = sumMoney(received.map((e) => e.amount));
  // O ano em curso contra o mesmo pedaço do ano anterior: contra o ano cheio, sempre perderia.
  const untilBefore = `${year - 1}${lastDay.slice(4)}`;
  const incomeBefore = sumMoney(
    input.income
      .filter(
        (e) =>
          e.currency === "BRL" &&
          e.pay_date.startsWith(String(year - 1)) &&
          e.pay_date <= untilBefore,
      )
      .map((e) => e.amount),
  );
  const closedMonths = partial ? Number(today.slice(5, 7)) - 1 : 12;
  const start = startPoint
    ? { date: startPoint.date, market: startPoint.market_value, invested: startPoint.invested }
    : null;
  return {
    year,
    partial,
    start,
    end: endPoint
      ? { date: endPoint.date, market: endPoint.market_value, invested: endPoint.invested }
      : null,
    newMoney,
    result,
    gain: result === null ? null : sumMoney([result, income]),
    bought: sumMoney(flows.map((f) => f.bought)),
    sold: sumMoney(flows.map((f) => f.sold)),
    returns: yearReturn ? { pct: yearReturn.portfolio, cdi: yearReturn.cdi } : null,
    income,
    incomeBefore: /^0(\.0+)?$/.test(incomeBefore) ? null : incomeBefore,
    incomeByMonth:
      closedMonths === 0
        ? null
        : divideMoney(
            sumMoney(
              received
                .filter((e) => Number(e.pay_date.slice(5, 7)) <= closedMonths)
                .map((e) => e.amount),
            ),
            closedMonths,
          ),
    incomeByTicker: [...byTicker.entries()]
      .map(([ticker, amounts]) => ({ ticker, amount: sumMoney(amounts) }))
      .sort((a, b) => {
        const diff = subtractMoney(b.amount, a.amount);
        return diff.startsWith("-")
          ? -1
          : /^0(\.0+)?$/.test(diff)
            ? a.ticker.localeCompare(b.ticker)
            : 1;
      }),
    darf: sumMoney(months.map((m) => m.darf)),
    darfPaid: sumMoney(months.flatMap((m) => (m.payment ? [m.payment.total] : []))),
    darfMonths: months.filter((m) => !/^0(\.0+)?$/.test(m.darf)).length,
    darfUncertain: months.some((m) => m.uncertain === true),
  };
}
