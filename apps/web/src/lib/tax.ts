/**
 * Leitura da apuração mensal do IR para a tela: termômetro do mês, DARFs a vencer e
 * vencidos, prejuízo a compensar hoje e o resumo de cada ano. A conta do imposto é
 * toda da API (regras com fonte); aqui só se soma e compara em centavos exatos.
 */
import { compareDecimal } from "./analysis";
import type { TaxLosses, TaxMonth } from "./api";
import { progressPercent, subtractMoney, sumMoney } from "./decimal";
import { formatMonthLong } from "./format";

/** "2026-05" → "Maio de 2026" (só a primeira letra maiúscula). */
export function monthTitle(key: string): string {
  const text = formatMonthLong(key);
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/** "AAAA-MM" pela data local. */
export function monthKey(today: Date): string {
  return `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}`;
}

export type Thermometer = {
  sales: string;
  limit: string;
  remaining: string;
  exceeded: boolean;
  /** 0–100, para a barra. */
  percent: number;
};

/** Vendas de ações do mês contra o limite de isenção (o do mês, se houver venda). */
export function thermometer(months: TaxMonth[], key: string, limitNow: string): Thermometer {
  const current = months.find((m) => m.month === key);
  const sales = current?.stock_sales ?? "0.00";
  const limit = current?.stock_exemption_limit ?? limitNow;
  const exceeded = compareDecimal(sales, limit) > 0;
  return {
    sales,
    limit,
    remaining: exceeded ? "0.00" : subtractMoney(limit, sales),
    exceeded,
    percent: progressPercent(sales, limit),
  };
}

/**
 * DARFs com valor a pagar e **sem pagamento informado**: os que vencem de hoje em diante
 * e os já vencidos. Marcado como pago (mesmo a menor) sai das duas listas; a tela mostra
 * o pagamento a menor no próprio mês. É a mesma regra do selo do menu e da Visão geral.
 *
 * Usa a situação da API (`status`, no fuso de São Paulo) quando ela vem; a data do
 * navegador só vale para respostas sem `status`.
 */
export function darfsByStatus(
  months: TaxMonth[],
  todayIso: string,
): { upcoming: TaxMonth[]; past: TaxMonth[] } {
  const payable = months.filter(
    (m) => m.due_date !== null && compareDecimal(m.darf, "0") > 0 && !m.payment,
  );
  const overdue = (m: TaxMonth) =>
    m.status ? m.status === "overdue" : (m.due_date as string) < todayIso;
  return {
    upcoming: payable.filter((m) => !overdue(m)),
    past: payable.filter(overdue).reverse(),
  };
}

/** Prejuízo a compensar hoje: o saldo depois do último mês com venda. */
export function carriedLosses(months: TaxMonth[], opening: TaxLosses): TaxLosses {
  const last = months.at(-1);
  if (!last) return opening;
  const after = (pool: keyof TaxLosses) =>
    last.pools.find((p) => p.pool === pool)?.loss_after ?? opening[pool] ?? "0.00";
  return { comum: after("comum"), fii: after("fii"), day_trade: after("day_trade") };
}

export function taxYears(months: TaxMonth[]): number[] {
  return [...new Set(months.map((m) => Number(m.month.slice(0, 4))))].sort((a, b) => b - a);
}

export type YearSummary = {
  stockSales: string;
  /** Lucro isento das ações (vendas do mês até o limite): vai para a declaração. */
  exemptGain: string;
  taxDue: string;
  withholding: string;
  darf: string;
  months: number;
};

export function yearSummary(months: TaxMonth[], year: number): YearSummary {
  const mine = months.filter((m) => m.month.startsWith(`${year}-`));
  return {
    stockSales: sumMoney(mine.map((m) => m.stock_sales)),
    exemptGain: sumMoney(mine.flatMap((m) => m.pools.map((p) => p.exempt_gain))),
    taxDue: sumMoney(mine.map((m) => m.tax_due)),
    withholding: sumMoney(mine.map((m) => m.withholding)),
    darf: sumMoney(mine.map((m) => m.darf)),
    months: mine.length,
  };
}

/** Janeiro a dezembro, com a apuração dos meses que têm venda. */
export function yearMonths(
  months: TaxMonth[],
  year: number,
): { month: string; item: TaxMonth | null }[] {
  return Array.from({ length: 12 }, (_, i) => {
    const month = `${year}-${String(i + 1).padStart(2, "0")}`;
    return { month, item: months.find((m) => m.month === month) ?? null };
  });
}
