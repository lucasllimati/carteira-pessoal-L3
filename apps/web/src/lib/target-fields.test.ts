import { describe, expect, it } from "vitest";

import type { Distribution } from "./rebalance";
import { startFields, targetFieldsReducer, UNDONE_NOTE } from "./target-fields";
import type { TargetFields } from "./target-fields";

const rows = [
  { ticker: "AAA3", value: "", held: true },
  { ticker: "BBB3", value: "", held: true },
  { ticker: "VALE3", value: "40", held: false },
];
const equal: Distribution = { values: { AAA3: "50", BBB3: "50", VALE3: "" }, count: 2 };
const weight: Distribution = { values: { AAA3: "70", BBB3: "30", VALE3: "" }, count: 2 };

describe("targetFieldsReducer", () => {
  it("começa com os valores das linhas, sem desfazer nem aviso", () => {
    expect(startFields(rows)).toEqual({
      values: { AAA3: "", BBB3: "", VALE3: "40" },
      before: null,
      note: null,
    });
  });

  it("distribuir troca os campos, guarda os de antes e escreve o aviso", () => {
    const next = targetFieldsReducer(startFields(rows), {
      type: "distribute",
      mode: "equal",
      result: equal,
    });

    expect(next.values).toEqual(equal.values);
    expect(next.before).toEqual({ AAA3: "", BBB3: "", VALE3: "40" });
    expect(next.note).toContain("Dividido por igual entre 2 ativos.");
    expect(next.note).toContain("Ficou sem meta: VALE3 (sem posição).");
  });

  it("distribuir de novo mantém o estado de antes da primeira distribuição", () => {
    const typed: TargetFields = {
      values: { AAA3: "10", BBB3: "90", VALE3: "" },
      before: null,
      note: null,
    };

    const once = targetFieldsReducer(typed, { type: "distribute", mode: "equal", result: equal });
    const twice = targetFieldsReducer(once, { type: "distribute", mode: "weight", result: weight });

    expect(twice.values).toEqual(weight.values);
    expect(twice.before).toEqual(typed.values);
    expect(targetFieldsReducer(twice, { type: "undo" }).values).toEqual(typed.values);
  });

  it("desfazer volta aos campos de antes, some com o botão e avisa", () => {
    const start = startFields(rows);
    const done = targetFieldsReducer(start, { type: "distribute", mode: "equal", result: equal });

    const undone = targetFieldsReducer(done, { type: "undo" });

    expect(undone).toEqual({ values: start.values, before: null, note: UNDONE_NOTE });
  });

  it("desfazer sem nada para desfazer não muda o estado", () => {
    const start = startFields(rows);

    expect(targetFieldsReducer(start, { type: "undo" })).toBe(start);
  });

  it("editar à mão muda só aquele campo e tira o desfazer e o aviso", () => {
    const done = targetFieldsReducer(startFields(rows), {
      type: "distribute",
      mode: "equal",
      result: equal,
    });

    const edited = targetFieldsReducer(done, { type: "edit", ticker: "AAA3", text: "60" });

    expect(edited).toEqual({
      values: { AAA3: "60", BBB3: "50", VALE3: "" },
      before: null,
      note: null,
    });
  });
});
