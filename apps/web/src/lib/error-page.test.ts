import { describe, expect, it } from "vitest";

import { errorReference } from "./error-page";

describe("errorReference", () => {
  it("devolve o digest do erro do servidor", () => {
    const error = Object.assign(new Error("segredo da consulta"), { digest: "a1B2-c3_D4" });
    expect(errorReference(error)).toBe("a1B2-c3_D4");
  });

  it("não devolve nada quando não há digest", () => {
    expect(errorReference(new Error("falhou"))).toBeNull();
    expect(errorReference("texto solto")).toBeNull();
    expect(errorReference(null)).toBeNull();
    expect(errorReference(undefined)).toBeNull();
  });

  it("recusa digest vazio, comprido demais ou com símbolos", () => {
    expect(errorReference({ digest: "" })).toBeNull();
    expect(errorReference({ digest: "a".repeat(33) })).toBeNull();
    expect(errorReference({ digest: "<script>alert(1)</script>" })).toBeNull();
    expect(errorReference({ digest: "abc def" })).toBeNull();
    expect(errorReference({ digest: 12345 })).toBeNull();
  });

  it("aceita o tamanho máximo", () => {
    expect(errorReference({ digest: "a".repeat(32) })).toBe("a".repeat(32));
  });
});
