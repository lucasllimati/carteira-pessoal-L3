import { describe, expect, it } from "vitest";

import { autofillPrice, clearAutofill, closeLookupReady, lookupKey } from "./close-price";

const TODAY = "2026-11-23";

describe("closeLookupReady", () => {
  it("busca com código completo e data válida até hoje", () => {
    expect(closeLookupReady("itsa4", "2024-01-02", TODAY, "BRL")).toBe(true);
    expect(closeLookupReady("HGLG11", "2024-01-02", TODAY, "BRL")).toBe(true);
    expect(closeLookupReady("VOO", "2024-01-02", TODAY, "USD")).toBe(true);
    expect(closeLookupReady("BRK.B", "2024-01-02", TODAY, "USD")).toBe(true);
  });

  it("não busca prefixos nem código que não combina com a moeda", () => {
    expect(closeLookupReady("PETR", "2024-01-02", TODAY, "BRL")).toBe(false);
    expect(closeLookupReady("VOO", "2024-01-02", TODAY, "BRL")).toBe(false);
    expect(closeLookupReady("ITSA4", "2024-01-02", TODAY, "USD")).toBe(false);
    expect(closeLookupReady("ITSA4;", "2024-01-02", TODAY, "BRL")).toBe(false);
  });

  it("não busca com data incompleta, futura ou antes de 2000", () => {
    expect(closeLookupReady("ITSA4", "2024-01", TODAY, "BRL")).toBe(false);
    expect(closeLookupReady("ITSA4", "2026-12-01", TODAY, "BRL")).toBe(false);
    expect(closeLookupReady("ITSA4", "1999-12-31", TODAY, "BRL")).toBe(false);
  });
});

describe("lookupKey", () => {
  it("junta código, data e moeda", () => {
    expect(lookupKey(" itsa4 ", "2024-01-02", "BRL")).toBe("ITSA4|2024-01-02|BRL");
  });
});

describe("autofillPrice", () => {
  it("preenche o campo vazio com o fechamento", () => {
    expect(autofillPrice("", "", "10,50")).toBe("10,50");
  });

  it("troca a sugestão anterior quando a data muda", () => {
    expect(autofillPrice("10,50", "10,50", "10,20")).toBe("10,20");
  });

  it("nunca troca um preço que a pessoa digitou", () => {
    expect(autofillPrice("9,87", "10,50", "10,20")).toBeNull();
    expect(autofillPrice("9,87", "", "10,20")).toBeNull();
  });

  it("não mexe quando o campo já tem o mesmo valor", () => {
    expect(autofillPrice("10,50", "10,50", "10,50")).toBeNull();
  });
});

describe("clearAutofill", () => {
  it("limpa o preço que a sugestão pôs quando ela deixa de valer", () => {
    expect(clearAutofill("10,50", "10,50")).toBe("");
  });

  it("nunca limpa o que a pessoa digitou", () => {
    expect(clearAutofill("9,87", "10,50")).toBeNull();
    expect(clearAutofill("9,87", "")).toBeNull();
  });
});
