/**
 * Filtros dos lançamentos de Finanças (ideia C7): o que a pessoa procura, os filtros que ela
 * guarda neste navegador, a soma do que apareceu e o CSV. O texto procurado (às vezes um
 * nome) nunca vai à API.
 */
import type { FinanceTransaction, PaymentWay } from "./api";
import { csvCell } from "./csv";
import { sumMoney, toCents } from "./decimal";
import type { CurrencyCode } from "./format";
import { formatDate } from "./format";
import { parseDecimalInput } from "./forms";
import { WAY_LABELS } from "./payment-ways";

export type Filters = {
  account: string;
  /** Id da categoria, `none` (sem categoria) ou vazio (todas). */
  category: string;
  q: string;
  /** Só os não conferidos. */
  pending: boolean;
  /** O ano inteiro do mês escolhido. */
  year: boolean;
  /** Só o que entrou ou só o que saiu; sem isto, os dois. */
  way?: "in" | "out";
  /** Um dia só (AAAA-MM-DD), quando se vem do calendário. */
  day?: string;
  /** O nome de quem deve ou pagou. */
  person?: string;
  /** Ligado a outro lançamento ou não. */
  link?: "with" | "without";
  /** Instituição da conta ("nubank"). */
  bank?: string;
  /** De onde o lançamento veio: Open Finance, arquivo ou à mão. */
  source?: FinanceTransaction["origin"];
  subcategory?: string;
  /** Valor mínimo e máximo, sem sinal, como a pessoa digitou. */
  min?: string;
  max?: string;
  /** Só compras parceladas. */
  installments?: boolean;
  /** Só o que tem parte de outra pessoa. */
  others?: boolean;
  /** Como foi pago. */
  paid?: PaymentWay;
  /** Só os que têm lembrete. */
  reminder?: boolean;
};
/** O que a tela sabe do lançamento e não vem nele. */
export type Extra = {
  text?: string;
  people?: readonly string[];
  linked?: boolean;
  bank?: string;
  way?: PaymentWay;
};
export const SOURCES: { value: FinanceTransaction["origin"]; label: string }[] = [
  { value: "bank", label: "Open Finance" },
  { value: "ofx", label: "Extrato do banco (OFX)" },
  { value: "table", label: "Planilha ou fatura" },
  { value: "manual", label: "À mão" },
];
export type SavedFilter = { name: string; filters: Filters };

export const NO_FILTERS: Filters = {
  account: "",
  category: "",
  q: "",
  pending: false,
  year: false,
};
export const FILTERS_KEY = "carteira:finance-filters";
export const MAX_SAVED = 12;
export const MAX_NAME = 40;

export const hasFilter = (f: Filters) =>
  Boolean(
    f.account ||
    f.category ||
    f.q ||
    f.pending ||
    f.way ||
    f.day ||
    f.bank ||
    f.source ||
    f.subcategory,
  ) || countMore(f) > 0;

/** Quantos dos "Mais filtros" estão em uso. */
export const countMore = (f: Filters) =>
  [f.person, f.link, f.min, f.max, f.installments, f.others, f.reminder, f.paid].filter(Boolean)
    .length;

/** Sem os "Mais filtros". */
export const NO_MORE = {
  person: undefined,
  link: undefined,
  min: undefined,
  max: undefined,
  installments: undefined,
  others: undefined,
  reminder: undefined,
  paid: undefined,
} satisfies Partial<Filters>;

const limit = (text: string | undefined) => {
  const value = text ? parseDecimalInput(text, 2) : null;
  return value === null ? null : toCents(value);
};

/** Sem acento e sem maiúscula: "saude" acha "Saúde". */
function plain(text: string): string {
  return text.normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase();
}

/** `extra`: o que a linha mostra e não vem no lançamento (subcategoria, quem deve, ligação). */
export function matches(item: FinanceTransaction, filters: Filters, extra: Extra = {}): boolean {
  if (filters.pending && item.reconciled) return false;
  if (filters.day && item.posted_on !== filters.day) return false;
  if (filters.way && filters.way !== (item.amount.startsWith("-") ? "out" : "in")) return false;
  if (filters.person && !extra.people?.includes(filters.person)) return false;
  if (filters.bank && filters.bank !== extra.bank) return false;
  if (filters.paid && filters.paid !== extra.way) return false;
  if (filters.source && filters.source !== item.origin) return false;
  if (
    filters.subcategory &&
    ![item, ...item.parts].some((part) => part.subcategory_id === filters.subcategory)
  )
    return false;
  if (filters.link && (filters.link === "with") !== (extra.linked === true)) return false;
  if (filters.installments && item.installment === null) return false;
  if (filters.reminder && item.reminder === null) return false;
  if (filters.others && item.own_share === null && item.reimbursed === "0.00") return false;
  const [min, max] = [limit(filters.min), limit(filters.max)];
  const size = toCents(item.amount.replace("-", ""));
  if ((min !== null && size < min) || (max !== null && size > max)) return false;
  const wanted = plain(filters.q.trim());
  const text = plain(
    [
      item.description,
      item.title ?? "",
      ...item.tags,
      item.reminder ?? "",
      ...item.related,
      item.reference_on ? formatDate(item.reference_on) : "",
      extra.text ?? "",
    ].join(" "),
  );
  // "1.500,00" e "1500,00" acham o mesmo valor.
  const value = item.amount.replace(".", ",");
  return text.includes(wanted) || value.includes(wanted.replace(/\./g, ""));
}

/** O que está guardado, só com o formato certo (o texto pode ter sido mexido). */
export function readSaved(text: string | null): SavedFilter[] {
  try {
    const raw: unknown = JSON.parse(text ?? "[]");
    if (!Array.isArray(raw)) return [];
    return raw
      .filter(
        (item): item is SavedFilter =>
          typeof item?.name === "string" &&
          ["account", "category", "q"].every((key) => typeof item.filters?.[key] === "string") &&
          ["pending", "year"].every((key) => typeof item.filters?.[key] === "boolean") &&
          [undefined, "in", "out"].includes(item.filters.way) &&
          (item.filters.paid === undefined || item.filters.paid in WAY_LABELS) &&
          [undefined, "with", "without"].includes(item.filters.link) &&
          [undefined, ...SOURCES.map((s) => s.value)].includes(item.filters.source) &&
          (["person", "min", "max", "bank", "subcategory"] as const).every((key) =>
            ["undefined", "string"].includes(typeof item.filters[key]),
          ),
      )
      .slice(0, MAX_SAVED);
  } catch {
    return [];
  }
}

/** Guarda com o nome; o mesmo nome troca o anterior. */
export function withSaved(saved: SavedFilter[], next: SavedFilter): SavedFilter[] {
  // O dia é de uma vez só: guardado, a lista viria vazia no mês seguinte.
  const filters = { ...next.filters };
  delete filters.day;
  return [...saved.filter((item) => item.name !== next.name), { ...next, filters }]
    .sort((a, b) => a.name.localeCompare(b.name, "pt-BR"))
    .slice(0, MAX_SAVED);
}

export type Total = { currency: CurrencyCode; out: string; in: string };

/** Quanto saiu e entrou no que apareceu, por moeda; transferência entre contas não conta. */
export function totals(items: FinanceTransaction[]): Total[] {
  const own = items.filter((item) => item.transfer_id === null);
  return [...new Set(own.map((item) => item.currency))].sort().map((currency) => {
    const amounts = own.filter((item) => item.currency === currency).map((item) => item.amount);
    return {
      currency,
      out: sumMoney(amounts.filter((a) => a.startsWith("-")).map((a) => a.slice(1))),
      in: sumMoney(amounts.filter((a) => !a.startsWith("-"))),
    };
  });
}

/** Para abrir no Excel em português: ponto e vírgula, vírgula decimal e BOM. */
export function transactionsCsv(
  items: FinanceTransaction[],
  names: { account: (id: string) => string; category: (id: string | null) => string },
): string {
  const lines = items.map((item) =>
    [
      csvCell(formatDate(item.posted_on)),
      csvCell(item.description),
      csvCell(names.category(item.category_id)),
      csvCell(names.account(item.account_id)),
      item.amount.replace(".", ","), // número: o sinal de menos é da conta, não de fórmula
      item.currency,
      csvCell(item.tags.join(", ")),
      csvCell(item.note ?? ""),
      item.transfer_id === null ? "" : "sim",
      item.reconciled ? "sim" : "",
      csvCell(item.title ?? ""),
      item.reference_on ? csvCell(formatDate(item.reference_on)) : "",
    ].join(";"),
  );
  const head =
    "Data;Descrição;Categoria;Conta;Valor;Moeda;Etiquetas;Anotação;Transferência;Conferido;Nome dado;Data de referência";
  return `\ufeff${[head, ...lines].join("\r\n")}\r\n`;
}

/** Os lançamentos separados por dia, na ordem recebida. */
export function byDay(items: FinanceTransaction[]) {
  const days = new Map<string, FinanceTransaction[]>();
  for (const item of items) days.set(item.posted_on, [...(days.get(item.posted_on) ?? []), item]);
  return [...days].map(([day, entries]) => ({ day, items: entries }));
}
