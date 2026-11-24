import { describe, expect, it } from "vitest";

import { autofillPrice, closeLookupReady } from "./close-price";

describe("closeLookupReady", () => {
  it("busca com ticker e data válidos até hoje", () => {
    expect(closeLookupReady("itsa4", "2024-01-02", "2026-11-23")).toBe(true);
  });

  it("não busca sem ticker, com data incompleta ou futura", () => {
    expect(closeLookupReady("", "2024-01-02", "2026-11-23")).toBe(false);
    expect(closeLookupReady("ITSA4;", "2024-01-02", "2026-11-23")).toBe(false);
    expect(closeLookupReady("ITSA4", "2024-01", "2026-11-23")).toBe(false);
    expect(closeLookupReady("ITSA4", "2026-12-01", "2026-11-23")).toBe(false);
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
