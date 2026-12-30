/**
 * A tabela de Lançamentos: as colunas, o que cada uma mostra, a ordem das linhas, a soma dos
 * marcados e o CSV. As escolhas da pessoa (colunas e ordem) ficam só neste navegador.
 */
import type { EntryFields, EntryLink, FinanceTransaction, PaymentWay, Subcategory } from "./api";
import { csvCell } from "./csv";
import { sumMoney, subtractMoney, toCents } from "./decimal";
import { entryOf } from "./entry-name";
import { reminderText } from "./entry-reminders";
import type { FinanceCategory } from "./finance";
import { type CurrencyCode, formatDate, formatMonthLong } from "./format";
import { WAY_LABELS } from "./payment-ways";
import { missingOf, ownOf } from "./reconcile";
import { isFixed, type People } from "./transaction-details";

/** Na ordem em que aparecem para quem nunca mexeu. `on`: já vem ligada. */
export const COLUMNS = [
  { id: "date", label: "Data", on: true },
  { id: "name", label: "Descrição", on: true },
  { id: "account", label: "Conta", on: true },
  { id: "category", label: "Categoria", on: true },
  { id: "subcategory", label: "Subcategoria", on: false },
  { id: "total", label: "Total", on: true, money: true },
  { id: "mine", label: "Minha parte", on: true, money: true },
  { id: "others", label: "Terceiros", on: true, money: true },
  { id: "link", label: "Vínculo", on: true },
  { id: "person", label: "Pessoas", on: false },
  { id: "reminder", label: "Lembrete", on: false },
  { id: "waiting", label: "Falta receber", on: false, money: true },
  { id: "refunded", label: "Devolução ligada", on: false, money: true },
  { id: "way", label: "Forma de pagamento", on: false },
  { id: "installment", label: "Parcela", on: false },
  { id: "invoice", label: "Fatura", on: false },
  { id: "reference", label: "Data de referência", on: false },
  { id: "tags", label: "Etiquetas", on: false },
  { id: "fixed", label: "Gasto fixo", on: false },
  { id: "parts", label: "Outras categorias", on: false },
  { id: "box", label: "Pago com a caixinha", on: false },
  { id: "note", label: "Observação", on: false },
  { id: "bank", label: "Texto do banco", on: false },
  { id: "origin", label: "De onde veio", on: false },
  { id: "chosen", label: "Quem pôs a categoria", on: false },
  { id: "currency", label: "Moeda", on: false },
  { id: "checked", label: "Conferido", on: true },
] as const satisfies readonly { id: string; label: string; on: boolean; money?: boolean }[];

export type ColumnId = (typeof COLUMNS)[number]["id"];
export type Choice = { id: ColumnId; on: boolean };
export type Sort = { id: ColumnId; down: boolean };
export type TableChoice = { table: boolean; columns: Choice[]; sort: Sort };

const BY_ID = new Map<string, { id: ColumnId; label: string; money?: boolean }>(
  COLUMNS.map((c) => [c.id, c]),
);
export const labelOf = (id: ColumnId) => BY_ID.get(id)?.label ?? id;
export const isMoney = (id: ColumnId) => BY_ID.get(id)?.money === true;
/** Sem ela não se sabe de que lançamento é a linha. */
export const LOCKED: ColumnId = "name";

export const TABLE_KEY = "carteira:finance-table";
export const defaultColumns = (): Choice[] => COLUMNS.map(({ id, on }) => ({ id, on }));
export const DEFAULT_TABLE: TableChoice = {
  table: false,
  columns: defaultColumns(),
  sort: { id: "date", down: true },
};

/** O que está guardado, só com colunas que existem; as novas entram no fim, como vêm. */
export function readTable(text: string | null): TableChoice {
  try {
    const raw = JSON.parse(text ?? "null") as Partial<TableChoice> | null;
    if (raw === null || typeof raw !== "object") return DEFAULT_TABLE;
    const seen = new Set<string>();
    const kept = (Array.isArray(raw.columns) ? raw.columns : []).flatMap((item) => {
      const known = BY_ID.get(item?.id);
      if (!known || seen.has(known.id)) return [];
      seen.add(known.id);
      return [{ id: known.id, on: item.on === true || known.id === LOCKED }];
    });
    const sorted = BY_ID.get(raw.sort?.id ?? "");
    return {
      table: raw.table === true,
      columns: [...kept, ...defaultColumns().filter((c) => !seen.has(c.id))],
      sort: sorted ? { id: sorted.id, down: raw.sort?.down === true } : DEFAULT_TABLE.sort,
    };
  } catch {
    return DEFAULT_TABLE;
  }
}

/** Leva a coluna `id` para o lugar da coluna `to`. */
export function moveColumn(columns: Choice[], id: ColumnId, to: ColumnId): Choice[] {
  const from = columns.findIndex((c) => c.id === id);
  const place = columns.findIndex((c) => c.id === to);
  if (from === -1 || place === -1 || from === place) return columns;
  const next = columns.filter((c) => c.id !== id);
  next.splice(place, 0, columns[from]);
  return next;
}

export type Context = {
  accounts: ReadonlyMap<string, string>;
  categories: readonly FinanceCategory[];
  subcategories: readonly Subcategory[];
  people: People;
  links: ReadonlyMap<string, readonly EntryLink[]>;
  boxed: ReadonlySet<string>;
  /** Só quando a tela precisa: a forma de cada um. */
  ways?: ReadonlyMap<string, PaymentWay>;
};

export function linksById(links: readonly EntryLink[]): Map<string, EntryLink[]> {
  const found = new Map<string, EntryLink[]>();
  for (const link of links)
    found.set(link.transaction_id, [...(found.get(link.transaction_id) ?? []), link]);
  return found;
}

const isOut = (item: FinanceTransaction) => item.amount.startsWith("-");
const signed = (item: FinanceTransaction, value: string) =>
  isOut(item) && value !== "0.00" ? `-${value}` : value;

/**
 * Quanto é da pessoa e quanto é de outros, com o sinal do lançamento. No gasto, o que foi pago
 * por alguém; na entrada, o que é devolução. Transferência não é de ninguém: `null`.
 */
export function sharesOf(item: FinanceTransaction): { mine: string; others: string } | null {
  if (item.transfer_id !== null) return null;
  const mine = ownOf(item);
  return {
    mine: signed(item, mine),
    others: signed(item, subtractMoney(item.amount.replace("-", ""), mine)),
  };
}

const ORIGIN = { manual: "À mão", ofx: "Extrato", table: "Planilha", bank: "Banco" } as const;
const CHOSEN = { rule: "Regra", manual: "Você", auto: "Automática" } as const;

/** O que o vínculo diz, do ponto de vista deste lançamento. */
export function linkText(item: FinanceTransaction, link: EntryLink, context: Context): string {
  if (link.kind === "transfer") {
    const other = context.accounts.get(link.other.account_id) ?? "outra conta";
    return isOut(item) ? `Foi para ${other}` : `Veio de ${other}`;
  }
  const { name } = entryOf(link.other);
  return isOut(item) ? `Devolvido por ${name}` : `Paga ${name}`;
}

/** Quem deve, quem pagou e quem só está ligado a ele. */
export function peopleIn(item: FinanceTransaction, people: People): string[] {
  const names = [
    ...(people.owes.get(item.id) ?? []).map((d) => d.who),
    people.paid.get(item.id),
    ...item.related,
  ];
  return [...new Set(names.filter((name): name is string => Boolean(name)))];
}

/** O texto da célula; dinheiro sai como decimal ("-10.00"), para a tela formatar. */
export function cellValue(id: ColumnId, item: FinanceTransaction, context: Context): string {
  switch (id) {
    case "date":
      return item.posted_on;
    case "reference":
      return item.reference_on ?? "";
    case "name":
      return entryOf(item).name;
    case "bank":
      return item.description;
    case "account":
      return context.accounts.get(item.account_id) ?? "Conta";
    case "category":
      return item.transfer_id !== null
        ? "Transferência"
        : (context.categories.find((c) => c.id === item.category_id)?.name ?? "");
    case "subcategory":
      return context.subcategories.find((s) => s.id === item.subcategory_id)?.name ?? "";
    case "total":
      return item.amount;
    case "mine":
      return sharesOf(item)?.mine ?? "";
    case "others": {
      const others = sharesOf(item)?.others ?? "";
      return others === "0.00" ? "" : others;
    }
    case "waiting": {
      const missing = missingOf(item);
      return missing === "0.00" ? "" : missing;
    }
    case "refunded":
      return item.reimbursed === "0.00" ? "" : item.reimbursed;
    case "link":
      return (context.links.get(item.id) ?? [])
        .map((link) => linkText(item, link, context))
        .join(", ");
    case "person":
      return peopleIn(item, context.people).join(", ");
    case "reminder":
      return reminderText(item);
    case "way": {
      const way = context.ways?.get(item.id);
      return way ? WAY_LABELS[way] : "";
    }
    case "installment":
      return item.installment ? `${item.installment.number} de ${item.installment.total}` : "";
    case "invoice":
      return item.invoice?.slice(0, 7) ?? "";
    case "tags":
      return item.tags.join(", ");
    case "fixed":
      return isFixed(item, context.subcategories) ? "Sim" : "";
    case "parts":
      return item.parts
        .map((p) => context.categories.find((c) => c.id === p.category_id)?.name ?? "Outra")
        .join(", ");
    case "box":
      return context.boxed.has(item.id) ? "Sim" : "";
    case "note":
      return item.note ?? "";
    case "origin":
      return ORIGIN[item.origin];
    case "chosen":
      return item.category_source ? CHOSEN[item.category_source] : "";
    case "currency":
      return item.currency;
    case "checked":
      return item.reconciled ? "Sim" : "";
  }
}

/** Como a pessoa lê: datas e meses por extenso; o resto como está. */
export function readable(id: ColumnId, value: string): string {
  if (value === "") return "";
  if (id === "date" || id === "reference") return formatDate(value);
  return id === "invoice" ? formatMonthLong(value) : value;
}

/** Em ordem pela coluna; o vazio fica sempre no fim e o empate mantém a ordem recebida. */
export function sortEntries(
  items: readonly FinanceTransaction[],
  { id, down }: Sort,
  context: Context,
): FinanceTransaction[] {
  const compare = (a: string, b: string) => {
    if (isMoney(id)) {
      const [x, y] = [toCents(a), toCents(b)];
      return x < y ? -1 : x > y ? 1 : 0;
    }
    return a.localeCompare(b, "pt-BR", { numeric: true });
  };
  return items
    .map((item) => ({ item, value: cellValue(id, item, context) }))
    .sort((a, b) => {
      if (a.value === "" || b.value === "") return Number(a.value === "") - Number(b.value === "");
      return down ? compare(b.value, a.value) : compare(a.value, b.value);
    })
    .map(({ item }) => item);
}

export type MarkedSum = {
  currency: CurrencyCode;
  out: string;
  in: string;
  /** Dos gastos: a parte da pessoa e a dos outros, sem sinal. */
  mine: string;
  others: string;
};

export function markedSums(items: readonly FinanceTransaction[]): MarkedSum[] {
  return [...new Set(items.map((item) => item.currency))].sort().map((currency) => {
    const own = items.filter((item) => item.currency === currency);
    const spent = own.filter(isOut);
    const shares = spent.flatMap((item) => sharesOf(item) ?? []);
    const plain = (values: string[]) => sumMoney(values.map((value) => value.replace("-", "")));
    return {
      currency,
      out: plain(spent.map((item) => item.amount)),
      in: plain(own.filter((item) => !isOut(item)).map((item) => item.amount)),
      mine: plain(shares.map((share) => share.mine)),
      others: plain(shares.map((share) => share.others)),
    };
  });
}

/** O que a tabela muda, como está agora: é o que o desfazer manda de volta. */
export const fieldsOf = (item: FinanceTransaction): EntryFields => ({
  id: item.id,
  category_id: item.category_id,
  category_source: item.category_source,
  subcategory_id: item.subcategory_id,
  is_fixed: item.is_fixed,
  reconciled: item.reconciled,
  tags: item.tags,
  title: item.title,
  paid_with: item.paid_with ?? "auto",
});

/** As colunas ligadas, na ordem da pessoa, para o Excel em português. */
export function tableCsv(
  items: readonly FinanceTransaction[],
  columns: readonly ColumnId[],
  context: Context,
): string {
  const lines = items.map((item) =>
    columns
      .map((id) => {
        const value = cellValue(id, item, context);
        // Dinheiro vai como número: o sinal de menos é da conta, não de fórmula.
        return isMoney(id) ? value.replace(".", ",") : csvCell(readable(id, value));
      })
      .join(";"),
  );
  return `\ufeff${[columns.map((id) => csvCell(labelOf(id))).join(";"), ...lines].join("\r\n")}\r\n`;
}

/** Do primeiro ao último clicado (Shift), na ordem da tela. */
export function rangeOf(ids: readonly string[], from: string | null, to: string): string[] {
  const [a, b] = [from === null ? -1 : ids.indexOf(from), ids.indexOf(to)];
  if (a === -1 || b === -1) return [to];
  return ids.slice(Math.min(a, b), Math.max(a, b) + 1);
}
