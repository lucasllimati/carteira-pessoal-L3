/**
 * Proventos de um ativo para a tela do ativo: mês a mês por tipo (dividendo, JCP,
 * rendimento), o total de cada ano e o que ainda vai cair. Conta em centavos (`decimal`),
 * nunca em `number`.
 *
 * - "Recebido" é o que tem data de pagamento até hoje; o resto é "a receber".
 * - Os meses sem nada entre o primeiro e o último pagamento entram com zero, para o
 *   gráfico não esconder os meses vazios.
 * - O anúncio da B3 só aparece quando ainda não virou provento estimado na carteira
 *   (mesmo tipo e mesma data de pagamento).
 */
import type { IncomeAnnounced, IncomeEventItem, IncomeKind } from "./api";
import { sumMoney } from "./decimal";
import type { CurrencyCode } from "./format";

export const INCOME_KINDS: IncomeKind[] = ["dividendo", "jcp", "rendimento", "outro"];

export type KindAmounts = Record<IncomeKind, string>;
export type IncomeMonth = { month: string; byKind: KindAmounts; total: string };
export type IncomeYear = { year: string; byKind: KindAmounts; total: string };
export type AssetIncome = {
  currency: CurrencyCode;
  /** Do mais antigo ao mais novo, com os meses vazios no meio. */
  months: IncomeMonth[];
  /** Do mais novo ao mais antigo. */
  years: IncomeYear[];
  /** Os tipos que aparecem em algum pagamento recebido, na ordem fixa. */
  kinds: IncomeKind[];
  total: string;
  upcoming: IncomeEventItem[];
  announced: IncomeAnnounced[];
};

const zero = (): KindAmounts => ({
  dividendo: "0.00",
  jcp: "0.00",
  rendimento: "0.00",
  outro: "0.00",
});

function nextMonth(month: string): string {
  const [year, m] = month.split("-").map(Number);
  return m === 12 ? `${year + 1}-01` : `${year}-${String(m + 1).padStart(2, "0")}`;
}

function add(target: KindAmounts, kind: IncomeKind, amount: string): void {
  target[kind] = sumMoney([target[kind], amount]);
}

const totalOf = (amounts: KindAmounts) => sumMoney(INCOME_KINDS.map((kind) => amounts[kind]));

export function assetIncome(
  events: IncomeEventItem[],
  announced: IncomeAnnounced[],
  ticker: string,
  today: string,
  /** Códigos ligados (recibos e direitos, ADR 0029: HGLG13 no HGLG11): somam junto. */
  linked: readonly string[] = [],
): AssetIncome {
  const codes = new Set([ticker, ...linked]);
  const own = events.filter((event) => codes.has(event.ticker));
  const received = own.filter((event) => event.pay_date <= today);
  const upcoming = own
    .filter((event) => event.pay_date > today)
    .sort((a, b) => a.pay_date.localeCompare(b.pay_date));

  const byMonth = new Map<string, KindAmounts>();
  const byYear = new Map<string, KindAmounts>();
  for (const event of received) {
    const month = event.pay_date.slice(0, 7);
    const year = event.pay_date.slice(0, 4);
    if (!byMonth.has(month)) byMonth.set(month, zero());
    if (!byYear.has(year)) byYear.set(year, zero());
    add(byMonth.get(month)!, event.kind, event.amount);
    add(byYear.get(year)!, event.kind, event.amount);
  }

  const months: IncomeMonth[] = [];
  const keys = [...byMonth.keys()].sort();
  if (keys.length > 0) {
    for (let month = keys[0]; month <= keys[keys.length - 1]; month = nextMonth(month)) {
      const byKind = byMonth.get(month) ?? zero();
      months.push({ month, byKind, total: totalOf(byKind) });
    }
  }
  const years = [...byYear.entries()]
    .sort(([a], [b]) => b.localeCompare(a))
    .map(([year, byKind]) => ({ year, byKind, total: totalOf(byKind) }));

  const seen = new Set(upcoming.map((event) => `${event.kind}|${event.pay_date}`));
  return {
    currency: own[0]?.currency ?? "BRL",
    months,
    years,
    kinds: INCOME_KINDS.filter((kind) => received.some((event) => event.kind === kind)),
    total: sumMoney(received.map((event) => event.amount)),
    upcoming,
    announced: announced.filter(
      (item) =>
        item.ticker === ticker &&
        item.pay_date > today &&
        !seen.has(`${item.kind}|${item.pay_date}`),
    ),
  };
}
