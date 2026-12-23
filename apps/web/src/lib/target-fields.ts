/**
 * Estado dos campos do formulário de metas por ativo: o que está escrito, o que havia antes
 * da distribuição automática (para "Desfazer") e o aviso dela. Puro, para testar sem tela.
 */
import { distributionNote } from "./rebalance";
import type { Distribution, DistributionMode, TickerTargetRow } from "./rebalance";

export type TargetFields = {
  values: Record<string, string>;
  /** Campos de antes da primeira distribuição desde a última edição à mão. */
  before: Record<string, string> | null;
  note: string | null;
};

export type TargetFieldsAction =
  | { type: "edit"; ticker: string; text: string }
  | { type: "distribute"; mode: DistributionMode; result: Distribution }
  | { type: "undo" };

export const UNDONE_NOTE = "Metas de antes restauradas.";

export function startFields(rows: TickerTargetRow[]): TargetFields {
  return {
    values: Object.fromEntries(rows.map((row) => [row.ticker, row.value])),
    before: null,
    note: null,
  };
}

export function targetFieldsReducer(state: TargetFields, action: TargetFieldsAction): TargetFields {
  switch (action.type) {
    case "edit":
      // Digitar à mão vira o novo ponto de partida: o desfazer e o aviso não valem mais.
      return {
        values: { ...state.values, [action.ticker]: action.text },
        before: null,
        note: null,
      };
    case "distribute":
      // Distribuir de novo mantém o estado de antes da primeira: o desfazer volta ao que a
      // pessoa tinha escrito, não à distribuição anterior.
      return {
        values: action.result.values,
        before: state.before ?? state.values,
        note: distributionNote(action.mode, action.result),
      };
    case "undo":
      return state.before ? { values: state.before, before: null, note: UNDONE_NOTE } : state;
  }
}
