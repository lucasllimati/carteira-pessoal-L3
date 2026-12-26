/**
 * Como a carteira mudou: compara a foto de uma data passada com a de hoje
 * (`GET /portfolio/snapshot`). Compara tamanho e forma, não ganho: o dinheiro novo está
 * dentro. Dinheiro em centavos (`decimal.ts`).
 */
import type { Snapshot } from "./api";
import { type ClassKey, classKey, classNameOf } from "./class-key";
import { percentOf, sumMoney, toCents } from "./decimal";

export type SnapshotAsset = Snapshot["assets"][number];

export type ClassChange = {
  assetClass: ClassKey;
  name: string;
  then: string;
  now: string;
  /** Parte da carteira em cada data, em % (nula quando a carteira estava vazia). */
  thenShare: string | null;
  nowShare: string | null;
};

export type SnapshotSummary = {
  then: { total: string; count: number };
  now: { total: string; count: number };
  byClass: ClassChange[];
  entered: SnapshotAsset[];
  left: SnapshotAsset[];
  more: SnapshotAsset[];
  less: SnapshotAsset[];
  /** Ativos que entram pelo custo em alguma das datas, por falta de preço. */
  atCost: number;
};

const held = (quantity: string) => Number(quantity) > 0;

const descending = (a: string, b: string) => {
  const diff = toCents(b) - toCents(a);
  return diff > BigInt(0) ? 1 : diff < BigInt(0) ? -1 : 0;
};

/** Com valores ocultos, a ordem é a do nome: a do valor diria quem é maior. */
export function snapshotSummary(
  assets: SnapshotAsset[],
  assetClass: ClassKey | null,
  hidden = false,
): SnapshotSummary {
  const rows = assetClass === null ? assets : assets.filter((a) => classKey(a) === assetClass);
  const before = rows.filter((a) => held(a.then.quantity));
  const after = rows.filter((a) => held(a.now.quantity));
  const both = before.filter((a) => held(a.now.quantity));
  const change = (a: SnapshotAsset) => Number(a.now.quantity) - Number(a.then.quantity);
  const then = sumMoney(before.map((a) => a.then.value));
  const now = sumMoney(after.map((a) => a.now.value));
  const classes = [...new Set(rows.map(classKey))].map((cls) => {
    const inClass = rows.filter((a) => classKey(a) === cls);
    const classThen = sumMoney(inClass.map((a) => a.then.value));
    const classNow = sumMoney(inClass.map((a) => a.now.value));
    return {
      assetClass: cls,
      name: classNameOf(inClass[0]),
      then: classThen,
      now: classNow,
      thenShare: percentOf(classThen, then, 2),
      nowShare: percentOf(classNow, now, 2),
    };
  });
  const order = (side: "then" | "now") => (a: SnapshotAsset, b: SnapshotAsset) =>
    hidden ? a.ticker.localeCompare(b.ticker) : descending(a[side].value, b[side].value);
  return {
    then: { total: then, count: before.length },
    now: { total: now, count: after.length },
    byClass: classes.sort((a, b) =>
      hidden ? a.name.localeCompare(b.name, "pt-BR") : descending(a.now, b.now),
    ),
    entered: after.filter((a) => !held(a.then.quantity)).sort(order("now")),
    left: before.filter((a) => !held(a.now.quantity)).sort(order("then")),
    more: both.filter((a) => change(a) > 0).sort(order("now")),
    less: both.filter((a) => change(a) < 0).sort(order("now")),
    atCost: rows.filter((a) => a.then.at_cost || a.now.at_cost).length,
  };
}

/** 31/12 do ano passado. */
export const lastYearEnd = (today: string) => `${Number(today.slice(0, 4)) - 1}-12-31`;

/** O mesmo dia do ano passado (29/02 vira 28/02). */
export function oneYearBefore(today: string): string {
  const monthDay = today.slice(5);
  return `${Number(today.slice(0, 4)) - 1}-${monthDay === "02-29" ? "02-28" : monthDay}`;
}

/** Data que a API aceita: completa, de 1900 em diante e anterior a hoje. */
export const isPastDay = (day: string, today: string) =>
  /^\d{4}-\d{2}-\d{2}$/.test(day) && day >= "1900-01-01" && day < today;
