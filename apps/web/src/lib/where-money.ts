/**
 * "Onde está o dinheiro": cada classe e cada ativo com o peso de hoje, a meta e quanto passa
 * ou falta. Em "Tudo" os pesos são sobre a carteira inteira, mas cada meta continua sendo a da
 * moeda dela (100% dos reais, 100% dos dólares), e por isso diz também o peso ali.
 */
import type { ClassSlice, Position } from "./api";
import { classKey, classNameOf } from "./class-key";
import type { CurrencyCode } from "./format";
import { positionValue } from "./weights";

export type WhereGoal = {
  currency: CurrencyCode;
  /** O peso de hoje na base da meta. */
  weight: string;
  target: string;
  /** Falta (+) ou sobra (−), na moeda da meta. */
  gap: string | null;
};

export type WhereRow = {
  key: string;
  label: string;
  value: string;
  weight: string;
  goals: WhereGoal[];
  /** Do que é a % da meta: "dos reais", "de Ações"; nulo quando é a do próprio peso. */
  base: string | null;
};

const heavier = (a: WhereRow, b: WhereRow) =>
  Number(b.weight) - Number(a.weight) || a.label.localeCompare(b.label);

/** `shown`: as classes na moeda da tela; `own`: as mesmas, cada uma na moeda dela. */
export function classWhere(shown: readonly ClassSlice[], own: readonly ClassSlice[]): WhereRow[] {
  const mixed = new Set(own.map((slice) => slice.currency)).size > 1;
  return shown
    .filter((slice) => slice.positions > 0)
    .map((slice) => {
      const mine = own.filter((other) => classKey(other) === classKey(slice));
      return {
        key: classKey(slice),
        label: classNameOf(slice),
        value: slice.current_value,
        weight: slice.weight_pct,
        goals: mine.flatMap((other) =>
          other.target_pct === null
            ? []
            : {
                currency: other.currency,
                weight: other.weight_pct,
                target: other.target_pct,
                gap: other.target_gap,
              },
        ),
        base: mixed ? "moeda" : null,
      };
    })
    .sort(heavier);
}

/** A meta de um ativo é dentro da classe dele. */
export function assetWhere(shown: readonly Position[], own: readonly Position[]): WhereRow[] {
  const originals = new Map(own.map((position) => [position.ticker, position]));
  return shown
    .map((position) => {
      const mine = originals.get(position.ticker) ?? position;
      return {
        key: position.ticker,
        label: position.ticker,
        value: positionValue(position),
        weight: position.weight_pct,
        goals:
          mine.target_pct === null
            ? []
            : [
                {
                  currency: mine.currency,
                  weight: mine.class_weight_pct,
                  target: mine.target_pct,
                  gap: mine.target_gap,
                },
              ],
        base: classNameOf(position),
      };
    })
    .sort(heavier);
}
