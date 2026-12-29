/** Ligar os marcados: um lançamento de um lado e um ou mais do outro. */
import type { Entry, EntryInput, FinanceTransaction, Receivable } from "./api";
import { draftOf, linkAmount, MAX_LINKS, moneyText, readDraft } from "./entry-editor";
import { leftOf } from "./reconcile";
import { itemKey, payable } from "./settlement";

export type LinkPlan = {
  /** O lado que tem um só. */
  anchor: FinanceTransaction;
  others: FinanceTransaction[];
  /** Mesmo valor em contas diferentes: pode ser só dinheiro mudando de conta. */
  transfer: boolean;
};

/** O que dá para ligar, ou a frase do que falta marcar. */
export function linkPlan(items: readonly FinanceTransaction[]): LinkPlan | string {
  if (items.some((item) => item.transfer_id !== null))
    return "Transferência já está ligada: tire-a da seleção.";
  if (new Set(items.map((item) => item.currency)).size > 1)
    return "Marque lançamentos da mesma moeda.";
  const out = items.filter((item) => item.amount.startsWith("-"));
  const into = items.filter((item) => !item.amount.startsWith("-"));
  if (out.length === 0 || into.length === 0)
    return "Marque a entrada e o gasto que ela paga (ou os gastos).";
  if (out.length > 1 && into.length > 1)
    return "De um dos lados, marque um só: uma entrada com vários gastos, ou um gasto com várias entradas.";
  const [anchor, others] = into.length === 1 ? [into[0], out] : [out[0], into];
  if (others.length > MAX_LINKS) return `Até ${MAX_LINKS} ligações de cada vez.`;
  return {
    anchor,
    others,
    transfer:
      others.length === 1 &&
      anchor.account_id !== others[0].account_id &&
      anchor.amount.replace("-", "") === others[0].amount.replace("-", "") &&
      [anchor, others[0]].every((item) => item.reimbursed === "0.00" && item.own_share === null),
  };
}

/** Os marcados que alguém deve, já escolhidos no acerto; `null` se algum gasto não é de ninguém. */
export function owedBy(plan: LinkPlan, open: Receivable[]): string[] | null {
  if (plan.anchor.amount.startsWith("-")) return null;
  const items = payable(open);
  const keys = plan.others.map((expense) =>
    items.filter((item) => item.expense?.id === expense.id).map(itemKey),
  );
  return keys.every((found) => found.length > 0) ? keys.flat() : null;
}

export type LinkLine = { other: FinanceTransaction; amount: string };

/** Quanto vai em cada ligação, na ordem, e o pedido pronto; ou a frase do que não deixa. */
export function linkBody(
  entry: Entry,
  others: readonly FinanceTransaction[],
): { lines: LinkLine[]; body: EntryInput } | string {
  const opened = draftOf(entry);
  const linked = new Set(opened.links.map((link) => link.other.id));
  const lines: LinkLine[] = [];
  let draft = opened;
  for (const other of others) {
    if (linked.has(other.id)) continue;
    const room = leftOf(other);
    const amount = linkAmount(draft, room);
    lines.push({ other, amount });
    if (amount !== "0.00")
      draft = { ...draft, links: [...draft.links, { other, room, amount: moneyText(amount) }] };
  }
  if (lines.length === 0) return "Estes já estão ligados.";
  if (lines.every((line) => line.amount === "0.00")) return "Não sobra valor para ligar.";
  if (draft.links.length > MAX_LINKS) return `Até ${MAX_LINKS} ligações por lançamento.`;
  const ready = readDraft(draft, { item: entry.transaction, draft: opened });
  return typeof ready === "string" ? ready : { lines, body: ready.body };
}
