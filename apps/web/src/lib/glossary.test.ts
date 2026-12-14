import { describe, expect, it } from "vitest";

import { GLOSSARY, glossaryMeaning } from "./glossary";

describe("GLOSSARY", () => {
  it("não repete termo nem deixa explicação vazia", () => {
    const terms = GLOSSARY.map((item) => item.term);

    expect(new Set(terms).size).toBe(terms.length);
    expect(GLOSSARY.every((item) => item.meaning.length > 20)).toBe(true);
  });
});

describe("siglas", () => {
  it("explica as siglas que aparecem nas telas", () => {
    const terms: string[] = GLOSSARY.map((item) => item.term);
    for (const sigla of ["CDI", "IPCA", "DARF", "IRRF", "IRPF", "JCP", "FII", "ETF", "BDR"]) {
      expect(terms).toContain(sigla);
    }
    expect(terms).toContain("Data com");
    expect(terms).toContain("Dividend yield (DY)");
    expect(terms).toContain("Yield on cost (YoC)");
  });
});

describe("métricas", () => {
  it("dá um nome só a cada conta de ganho (revisão 2026-12-14, item 2)", () => {
    const terms: string[] = GLOSSARY.map((item) => item.term);
    for (const name of [
      "Resultado",
      "Lucro nas vendas",
      "Ganho",
      "Dinheiro novo",
      "Rentabilidade",
    ]) {
      expect(terms).toContain(name);
    }
    expect(glossaryMeaning("Resultado")).toContain("ainda sem vender");
    expect(glossaryMeaning("Ganho")).toContain("Dinheiro novo não é ganho");
  });
});

describe("glossaryMeaning", () => {
  it("dá o texto do termo, o mesmo da lista", () => {
    expect(glossaryMeaning("p.p.")).toContain("Pontos percentuais");
    expect(glossaryMeaning("Taxa de poupança")).toContain("20%");
  });
});
