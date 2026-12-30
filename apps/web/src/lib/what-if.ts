/**
 * "Ver na minha carteira": quanto cada acompanhado pesaria se a pessoa pusesse um valor nele. Só
 * uma conta na tela, em centavos: nada é gravado e nada sai daqui.
 */
import type { AssetClass, ClassSlice, Position, WatchItem } from "./api";
import { classKey, classNameOf } from "./class-key";
import { percentOf, sumMoney, toCents } from "./decimal";
import { positionValue } from "./weights";

export type WhatIfRow = {
  key: string;
  label: string;
  /** Peso de hoje e depois, em %. */
  before: string;
  after: string;
  /** Mudou por causa da simulação. */
  touched: boolean;
};

export type Addition = { ticker: string; asset_class: AssetClass; amount: string };

const share = (part: string, whole: string) => percentOf(part, whole, 2) ?? "0.00";
const heavier = (a: WhatIfRow, b: WhatIfRow) =>
  Number(b.after) - Number(a.after) || a.label.localeCompare(b.label);

/** Os acompanhados que ainda não estão na carteira. */
export const notHeld = (watch: readonly WatchItem[], positions: readonly Position[]) =>
  watch.filter((item) => !positions.some((p) => p.ticker === item.ticker));

/** `classes` e `positions` já na moeda da tela; a base é a carteira inteira, sem a reserva. */
export function whatIf(
  classes: readonly ClassSlice[],
  positions: readonly Position[],
  additions: readonly Addition[],
): { classes: WhatIfRow[]; assets: WhatIfRow[]; total: string } {
  const added = additions.filter((item) => toCents(item.amount) > BigInt(0));
  const today = sumMoney(classes.map((slice) => slice.current_value));
  const total = sumMoney([today, ...added.map((item) => item.amount)]);
  const row = (key: string, label: string, now: string, more: string[]): WhatIfRow => ({
    key,
    label,
    before: share(now, today),
    after: share(sumMoney([now, ...more]), total),
    touched: more.length > 0,
  });
  const amountsOf = (key: string) =>
    added.filter((item) => item.asset_class === key).map((item) => item.amount);
  const own = new Set(classes.map((slice) => classKey(slice)));
  const fresh = [...new Set(added.map((item) => item.asset_class))].filter((k) => !own.has(k));
  return {
    total,
    classes: [
      ...classes
        .filter((slice) => toCents(slice.current_value) > BigInt(0))
        .map((slice) =>
          row(classKey(slice), classNameOf(slice), slice.current_value, amountsOf(classKey(slice))),
        ),
      ...fresh.map((kind) =>
        row(kind, classNameOf({ asset_class: kind }), "0.00", amountsOf(kind)),
      ),
    ].sort(heavier),
    assets: [
      ...positions.map((p) => row(p.ticker, p.ticker, positionValue(p), [])),
      ...added.map((item) => row(item.ticker, item.ticker, "0.00", [item.amount])),
    ].sort(heavier),
  };
}
