/** O que falta conferir antes de dar o mês por fechado, numa lista só. */
import type { AccountClosing, FinanceSummary, RecurringOccurrence } from "./api";
import { toCents } from "./decimal";
import { count, pick } from "./plural";

type CheckedAccount = Pick<AccountClosing, "difference" | "checked_on">;

/** Conferido no último dia do período e igual ao do banco. */
const matches = (account: CheckedAccount, lastDay: string) =>
  account.checked_on === lastDay &&
  account.difference !== null &&
  toCents(account.difference) === BigInt(0);

export type CheckItem = {
  id: string;
  text: string;
  done: boolean;
  href: string;
  action: string;
};

export function closeChecklist(input: {
  month: string;
  /** `null`: não deu para ler; a linha não aparece. */
  summary: Pick<FinanceSummary, "accounts" | "to_reconcile" | "incomplete"> | null;
  closing: { as_of: string; accounts: readonly CheckedAccount[] } | null;
  due: readonly Pick<RecurringOccurrence, "state">[] | null;
  /** O extrato da B3 do mês ainda não foi importado. */
  statementMissing: boolean;
  /** Há provento do mês só com o valor do anúncio. */
  estimatedIncome: boolean;
  /** Algum gasto do mês sem categoria. */
  uncategorized: boolean;
}): CheckItem[] {
  const { summary, closing, due } = input;
  const items: CheckItem[] = [];
  const add = (id: string, n: number | boolean, todo: string, ok: string, to: [string, string]) =>
    items.push({ id, text: n ? todo : ok, done: !n, href: to[0], action: to[1] });
  if (summary && summary.accounts.length > 0) {
    const accounts = summary.incomplete.find((i) => i.month === input.month)?.accounts.length ?? 0;
    add(
      "statements",
      accounts,
      `${count(accounts, "conta")} com possível falta de extrato`,
      "Extratos das contas",
      ["/financas?aba=importar", "Importar"],
    );
    add(
      "resolve",
      summary.to_reconcile,
      `${count(summary.to_reconcile, "lançamento")} para resolver`,
      "Lançamentos resolvidos",
      ["/financas?aba=conciliar", "Resolver"],
    );
    add("categories", input.uncategorized, "Há gastos sem categoria", "Gastos com categoria", [
      "/financas?aba=lancamentos",
      "Categorizar",
    ]);
  }
  if (due && due.length > 0) {
    const open = due.filter((item) => item.state === "open").length;
    add(
      "bills",
      open,
      `${count(open, "conta fixa", "contas fixas")} sem ${pick(open, "lançamento", "lançamentos")}`,
      "Contas fixas do mês",
      ["/financas?aba=lancamentos", "Conferir"],
    );
  }
  if (closing && closing.accounts.length > 0) {
    const open = closing.accounts.filter((a) => !matches(a, closing.as_of)).length;
    add(
      "balances",
      open,
      `${count(open, "saldo")} para conferir com o banco`,
      "Saldos iguais aos do banco",
      ["/financas?aba=saldo", "Conferir"],
    );
  }
  if (input.statementMissing)
    add("b3", true, "Extrato da B3 do mês por importar", "", ["/importar", "Importar"]);
  if (input.estimatedIncome)
    add("income", true, "Há provento com o valor estimado do anúncio", "", [
      "/proventos",
      "Conferir",
    ]);
  return items;
}
