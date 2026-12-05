import { describe, expect, it } from "vitest";

import { parseTags, tagError } from "./tags";

describe("parseTags", () => {
  it("separa por vírgula, tira vazios e repetidas sem diferenciar maiúsculas", () => {
    expect(parseTags(" Viagem ,, saúde, VIAGEM ,")).toEqual(["Viagem", "saúde"]);
  });
});

describe("tagError", () => {
  it("avisa o limite de quantidade e de tamanho", () => {
    expect([
      tagError(["a", "b", "c", "d", "e", "f"]),
      tagError(["x".repeat(25)]),
      tagError(["viagem"]),
    ]).toEqual(["Até 5 etiquetas por lançamento.", "Cada etiqueta tem até 24 caracteres.", null]);
  });
});
