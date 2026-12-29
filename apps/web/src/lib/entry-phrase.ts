/** O lançamento novo escrito numa frase: o que a API leu dela, posto no formulário. */
import type { EntryPhrase, FinanceAccount } from "./api";
import { type Draft, moneyText } from "./entry-editor";
import { entryOf } from "./entry-name";
import type { FinanceCategory } from "./finance";
import { formatDate, formatMoney } from "./format";

/** Só troca o que a frase diz ou o que o app sabe; a conta sem certeza continua a de antes. */
export function withPhrase(
  draft: Draft,
  read: EntryPhrase,
  accounts: readonly FinanceAccount[],
  categories: readonly FinanceCategory[],
): Draft {
  const account_id =
    read.account_id !== null && accounts.some((a) => a.id === read.account_id)
      ? read.account_id
      : draft.account_id;
  const card = accounts.find((a) => a.id === account_id)?.kind === "credit_card";
  // No cartão, o que entra é estorno de um gasto.
  const kind = read.direction === "out" || card ? "expense" : "income";
  const found = categories.find((c) => c.id === read.category_id);
  // O resgate usa a categoria da aplicação, que é do tipo gasto; no cartão não se guarda dinheiro.
  const category = found && (found.neutral ? !card : found.kind === kind) ? found : undefined;
  return {
    ...draft,
    purpose: category?.neutral ? "moved" : "mine",
    move_to: "",
    direction: read.direction,
    account_id,
    posted_on: read.posted_on,
    amount: read.amount === null ? draft.amount : moneyText(read.amount),
    name: read.name || draft.name,
    category_id: category?.id ?? "",
    subcategory_id: category ? (read.subcategory_id ?? "") : "",
    parts: [],
    people: [],
    links: [],
    created: [],
    missing: null,
    debts: [],
    paid_with: read.direction === "out" && !card ? (read.paid_with ?? "auto") : "auto",
    repeat: read.installments === null ? "once" : "installments",
    count: String(read.installments ?? 2),
    number: "1",
  };
}

/** O que falta ou merece um olhar antes de salvar. */
export function phraseNotes(
  read: EntryPhrase,
  accountName: (id: string) => string,
): { warn: string | null; notes: string[] } {
  const { last, similar } = read;
  const notes = [
    read.amount === null && "Falta o valor.",
    read.name === "" && "Falta dizer o que foi.",
    read.amount_from_last && last && `O valor é o do último, de ${formatDate(last.posted_on)}.`,
    last?.category_id != null &&
      `A categoria é a que você usou em ${entryOf(last).name}, em ${formatDate(last.posted_on)}.`,
  ].filter((note): note is string => typeof note === "string");
  return {
    warn: similar
      ? `Já existe um de ${formatMoney(similar.amount.replace("-", ""), similar.currency)}: ${entryOf(similar).name}, em ${formatDate(similar.posted_on)}, em ${accountName(similar.account_id)}. Se for o mesmo, não salve.`
      : null,
    notes,
  };
}
