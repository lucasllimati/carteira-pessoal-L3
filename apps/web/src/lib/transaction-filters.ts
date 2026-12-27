/**
 * Filtros dos lançamentos de Finanças (ideia C7): o que a pessoa procura, os filtros que ela
 * guarda neste navegador, a soma do que apareceu e o CSV. O texto procurado (às vezes um
 * nome) nunca vai à API.
 */
import type { FinanceTransaction } from "./api";
import { csvCell } from "./csv";
import { sumMoney } from "./decimal";
import type { CurrencyCode } from "./format";
import { formatDate } from "./format";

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
};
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
  Boolean(f.account || f.category || f.q || f.pending || f.way || f.day);

/** Sem acento e sem maiúscula: "saude" acha "Saúde". */
function plain(text: string): string {
  return text.normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase();
}

/** `extra`: o que a linha mostra e não vem no lançamento (subcategoria, quem deve). */
export function matches(item: FinanceTransaction, filters: Filters, extra = ""): boolean {
  if (filters.pending && item.reconciled) return false;
  if (filters.day && item.posted_on !== filters.day) return false;
  if (filters.way && filters.way !== (item.amount.startsWith("-") ? "out" : "in")) return false;
  const wanted = plain(filters.q.trim());
  const text = plain([item.description, item.title ?? "", ...item.tags, extra].join(" "));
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
          [undefined, "in", "out"].includes(item.filters.way),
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
    ].join(";"),
  );
  const head =
    "Data;Descrição;Categoria;Conta;Valor;Moeda;Etiquetas;Anotação;Transferência;Conferido;Nome dado";
  return `\ufeff${[head, ...lines].join("\r\n")}\r\n`;
}

/** Os lançamentos separados por dia, na ordem recebida. */
export function byDay(items: FinanceTransaction[]) {
  const days = new Map<string, FinanceTransaction[]>();
  for (const item of items) days.set(item.posted_on, [...(days.get(item.posted_on) ?? []), item]);
  return [...days].map(([day, entries]) => ({ day, items: entries }));
}
