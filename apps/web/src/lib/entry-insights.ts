/**
 * Os lançamentos filtrados em gráficos: o que saiu e entrou de verdade, por grupo e por dia, e a
 * comparação com o período anterior. Centavos em `bigint`, texto decimal fora daqui.
 */
import type { FinanceTransaction, PaymentWay } from "./api";
import { fromCents, progressPercent, sumMoney, toCents } from "./decimal";
import { entryName } from "./entry-name";
import { type FinanceCategory, OWED_CATEGORY, shiftMonth } from "./finance";
import type { CurrencyCode } from "./format";
import { ownOf } from "./reconcile";
import type { Filters } from "./transaction-filters";

const ZERO = BigInt(0);
export type Way = "out" | "in";
export type GroupBy = "category" | "subcategory" | "place" | "account" | "way";

/** Um pedaço de um lançamento: o que é de uma categoria só. */
export type Piece = {
  item: FinanceTransaction;
  way: Way;
  category_id: string | null;
  subcategory_id: string | null;
  /** Sem sinal; negativo só no estorno, que abate o gasto. */
  value: string;
};

/**
 * O que conta como gasto e renda, com a parte da pessoa: fora transferências, categorias fora dos
 * totais e o que é de outra pessoa. A mesma leitura do Resumo. Com a categoria ou a subcategoria
 * no filtro, só o pedaço dela.
 */
export function piecesOf(
  items: readonly FinanceTransaction[],
  categories: readonly FinanceCategory[],
  cards: ReadonlySet<string>,
  only: Pick<Filters, "category" | "subcategory"> = { category: "" },
): Piece[] {
  const known = new Map(categories.map((c) => [c.id, c]));
  const found: Piece[] = [];
  for (const item of items) {
    if (item.transfer_id !== null) continue;
    const own = toCents(ownOf(item));
    const size = toCents(item.amount.replace("-", ""));
    if (own <= ZERO || size === ZERO) continue;
    let rest = own;
    const cut = item.parts.map((part) => {
      const value = (toCents(part.amount) * own) / size;
      rest -= value;
      return { ...part, value };
    });
    for (const part of [...cut, { ...item, value: rest }]) {
      const category = part.category_id === null ? undefined : known.get(part.category_id);
      if (part.value === ZERO || category?.neutral || category?.name === OWED_CATEGORY) continue;
      if (only.category === "none" && part.category_id !== null) continue;
      if (only.category && only.category !== "none" && part.category_id !== only.category) continue;
      if (only.subcategory && part.subcategory_id !== only.subcategory) continue;
      const refund =
        !item.amount.startsWith("-") &&
        (category ? category.kind === "expense" : cards.has(item.account_id));
      found.push({
        item,
        way: item.amount.startsWith("-") || refund ? "out" : "in",
        category_id: part.category_id,
        subcategory_id: part.subcategory_id,
        value: fromCents(refund ? -part.value : part.value),
      });
    }
  }
  return found;
}

export const totalOf = (pieces: readonly Piece[], way: Way) =>
  sumMoney(pieces.filter((p) => p.way === way).map((p) => p.value));

/** As moedas do que aparece, com o real na frente. */
export const currenciesOf = (items: readonly FinanceTransaction[]): CurrencyCode[] =>
  [...new Set(items.map((i) => i.currency))].sort(
    (a, b) => Number(b === "BRL") - Number(a === "BRL") || a.localeCompare(b),
  );

/** "MERCADO X 12/03" e "MERCADO X 15/04" são o mesmo lugar. */
const placeOf = (name: string) => name.replace(/\s*[-*]?\s*\d[\d/.*-]*$/u, "").trim() || name;

export type GroupRow = {
  key: string;
  label: string;
  now: string;
  before: string;
  /** Agora menos antes, com sinal. */
  diff: string;
  /** Quantos lançamentos agora. */
  count: number;
  /** Larguras das barras contra o maior dos dois períodos. */
  width: number;
  widthBefore: number;
};

/** Do maior para o menor agora; o que só existia antes vai no fim. */
export function groupRows(
  now: readonly Piece[],
  before: readonly Piece[],
  way: Way,
  by: GroupBy,
  name: (by: GroupBy, id: string | null) => string,
  ways: ReadonlyMap<string, PaymentWay> = new Map(),
): GroupRow[] {
  type Group = { label: string; now: bigint; before: bigint; ids: Set<string> };
  const groups = new Map<string, Group>();
  const add = (piece: Piece, when: "now" | "before") => {
    if (piece.way !== way) return;
    const id =
      by === "category"
        ? piece.category_id
        : by === "subcategory"
          ? piece.subcategory_id
          : by === "way"
            ? (ways.get(piece.item.id) ?? "other")
            : piece.item.account_id;
    const place = by === "place" ? placeOf(entryName(piece.item.description).name) : "";
    const key = by === "place" ? place.toLocaleLowerCase("pt-BR") : (id ?? "none");
    const group = groups.get(key) ?? {
      label: by === "place" ? place : name(by, id),
      now: ZERO,
      before: ZERO,
      ids: new Set<string>(),
    };
    group[when] += toCents(piece.value);
    if (when === "now") group.ids.add(piece.item.id);
    groups.set(key, group);
  };
  for (const piece of now) add(piece, "now");
  for (const piece of before) add(piece, "before");
  const rows = [...groups].filter(([, g]) => g.now !== ZERO || g.before !== ZERO);
  const top = rows.reduce((max, [, g]) => {
    const larger = g.now > g.before ? g.now : g.before;
    return larger > max ? larger : max;
  }, ZERO);
  const width = (value: bigint) =>
    value <= ZERO ? 0 : progressPercent(fromCents(value), fromCents(top));
  return rows
    .sort(
      ([, a], [, b]) =>
        Number(b.now - a.now) ||
        Number(b.before - a.before) ||
        a.label.localeCompare(b.label, "pt-BR"),
    )
    .map(([key, g]) => ({
      key,
      label: g.label,
      now: fromCents(g.now),
      before: fromCents(g.before),
      diff: fromCents(g.now - g.before),
      count: g.ids.size,
      width: width(g.now),
      widthBefore: width(g.before),
    }));
}

/** O que mais subiu e o que mais caiu; nulo se nada foi nessa direção. */
export function biggestMoves(rows: readonly GroupRow[]) {
  const sorted = [...rows].sort((a, b) => Number(toCents(b.diff) - toCents(a.diff)));
  const [up, down] = [sorted[0], sorted.at(-1)];
  return {
    up: up && toCents(up.diff) > ZERO ? up : null,
    down: down && toCents(down.diff) < ZERO ? down : null,
  };
}

export type Slot = { key: string; out: string; in: string; left: string };

/** Um por dia do mês ou por mês do ano, também os vazios, e o que sobrou até ali. */
export function timeline(pieces: readonly Piece[], month: string, year: boolean): Slot[] {
  const [y, m] = month.split("-").map(Number);
  const days = new Date(Date.UTC(y, m, 0)).getUTCDate();
  const two = (n: number) => String(n).padStart(2, "0");
  const keys = year
    ? Array.from({ length: 12 }, (_, i) => `${y}-${two(i + 1)}`)
    : Array.from({ length: days }, (_, i) => `${month}-${two(i + 1)}`);
  const sums = new Map(keys.map((key) => [key, { out: ZERO, in: ZERO }]));
  for (const piece of pieces) {
    const slot = sums.get(piece.item.posted_on.slice(0, year ? 7 : 10));
    if (slot) slot[piece.way] += toCents(piece.value);
  }
  let left = ZERO;
  return keys.map((key) => {
    const slot = sums.get(key) ?? { out: ZERO, in: ZERO };
    left += slot.in - slot.out;
    return { key, out: fromCents(slot.out), in: fromCents(slot.in), left: fromCents(left) };
  });
}

/** O mês de antes ou o ano de antes. */
export const monthBefore = (month: string, year: boolean) => shiftMonth(month, year ? -12 : -1);

/**
 * No mês (ou ano) que ainda corre, os dois lados vão só até hoje: comparar um mês pela metade com
 * um inteiro sempre pareceria economia. `null` = período já fechado.
 */
export function cutDay(month: string, year: boolean, today: string): string | null {
  const size = year ? 4 : 7;
  return month.slice(0, size) === today.slice(0, size) ? today.slice(size + 1) : null;
}

/** Só até o dia do corte, em qualquer dos dois períodos. */
export const untilCut = (items: readonly FinanceTransaction[], cut: string | null, year: boolean) =>
  items.filter((item) => cut === null || item.posted_on.slice(year ? 5 : 8) <= cut);

/** Estes filtros só valem no período aberto: o dia escolhido e as ligações lidas dele. */
export const canCompare = (filters: Filters) => !filters.day && filters.link === undefined;
