import { describe, expect, it } from "vitest";

import { parseDecimalInput } from "./forms";
import {
  caretAfter,
  editNumber,
  fromApi,
  groupNumber,
  maskNumber,
  type MaskOptions,
  readPasted,
} from "./number-mask";

const MONEY: MaskOptions = { decimals: 2, fill: 2 };
const PRICE: MaskOptions = { decimals: 8, fill: 2 };
const SIGNED: MaskOptions = { ...MONEY, negative: true };

/** Digita tecla por tecla, como no campo, com o cursor no fim. */
function type(keys: string, options = MONEY, start = ""): { raw: string; shown: string } {
  let raw = start;
  let shown = groupNumber(raw);
  for (const key of keys) {
    const text = shown + key;
    raw = editNumber(shown, text, text.length, options).raw;
    shown = groupNumber(raw);
  }
  return { raw, shown };
}

describe("exibição", () => {
  it("pontua os milhares sem tocar nas casas", () => {
    expect(groupNumber("1234567,8")).toBe("1.234.567,8");
    expect(groupNumber("999")).toBe("999");
    expect(groupNumber("1000,")).toBe("1.000,");
    expect(groupNumber("-1500,5")).toBe("-1.500,5");
    expect(groupNumber("")).toBe("");
  });

  it("completa os centavos fora da edição", () => {
    expect(maskNumber("1500", 2)).toBe("1.500,00");
    expect(maskNumber("1500,5", 2)).toBe("1.500,50");
    expect(maskNumber("1500,", 2)).toBe("1.500,00");
    expect(maskNumber("0,123456", 2)).toBe("0,123456");
    expect(maskNumber("1500", 0)).toBe("1.500");
    expect(maskNumber("1500,", 0)).toBe("1.500");
  });

  it("não inventa valor para o vazio nem para o que não é número", () => {
    expect(maskNumber("", 2)).toBe("");
    expect(maskNumber("-", 2)).toBe("-");
    expect(maskNumber("12.345", 2)).toBe("12.345");
  });
});

describe("digitação", () => {
  it("vira texto simples para o formulário e pontuado na tela", () => {
    expect(type("1234567,89")).toEqual({ raw: "1234567,89", shown: "1.234.567,89" });
  });

  it("aceita o ponto do teclado numérico como vírgula", () => {
    expect(type("1500.75").raw).toBe("1500,75");
    expect(type(".5").raw).toBe("0,5");
  });

  it("para nas casas do campo e ignora letras e a segunda vírgula", () => {
    expect(type("10,999").raw).toBe("10,99");
    expect(type("1a2b").raw).toBe("12");
    expect(type("1,2,3").raw).toBe("1,23");
    expect(type("0,12345678", PRICE).raw).toBe("0,12345678");
  });

  it("só aceita o menos onde pode", () => {
    expect(type("-350,00", SIGNED).raw).toBe("-350,00");
    expect(type("-350").raw).toBe("350");
  });

  it("sempre devolve algo que o formulário lê, sem ambiguidade", () => {
    for (const keys of ["2500", "12345", "1000000", "0,5", "7,"]) {
      const { raw } = type(keys);
      expect(parseDecimalInput(raw.replace(/,$/, ""), 2)).not.toBeNull();
    }
    expect(parseDecimalInput(type("2500").raw, 2)).toBe("2500");
  });
});

describe("cursor", () => {
  it("continua depois do mesmo dígito quando entra um ponto de milhar", () => {
    // "1.234" com o cursor depois do 2, digitando 9: "1.2934" → "12.934".
    expect(editNumber("1.234", "1.2934", 4, MONEY)).toEqual({ raw: "12934", caret: 4 });
  });

  it("apagar um ponto não muda o valor e o cursor passa por ele", () => {
    expect(editNumber("1.234", "1234", 1, MONEY)).toEqual({ raw: "1234", caret: 1 });
  });

  it("trocar tudo por uma tecla começa de novo", () => {
    expect(editNumber("1.500,00", "7", 1, MONEY)).toEqual({ raw: "7", caret: 1 });
  });

  it("começando pela vírgula, segue depois do zero que entrou", () => {
    expect(editNumber("", ",", 1, MONEY)).toEqual({ raw: "0,", caret: 2 });
  });

  it("acha a posição no texto pontuado", () => {
    expect(caretAfter("1.234.567", 4)).toBe(5);
    expect(caretAfter("1.234", 9)).toBe(5);
  });
});

describe("colar", () => {
  it("lê os formatos comuns", () => {
    expect(readPasted("R$ 1.234,56", MONEY)).toBe("1234,56");
    expect(readPasted("R$\u00a01.234,56", MONEY)).toBe("1234,56");
    expect(readPasted("1234.56", MONEY)).toBe("1234,56");
    expect(readPasted("1,234.56", MONEY)).toBe("1234,56");
    expect(readPasted("US$ 1,234,567.89", MONEY)).toBe("1234567,89");
    expect(readPasted("-350,00", SIGNED)).toBe("-350,00");
  });

  it("em dinheiro, 2.500 é milhar; em preço, pede a vírgula", () => {
    expect(readPasted("2.500", MONEY)).toBe("2500");
    expect(readPasted("2.500", PRICE)).toBe("2.500");
    expect(parseDecimalInput(readPasted("2.500", PRICE), 8)).toBeNull();
  });

  it("não corta casas a mais nem some com o sinal: o formulário recusa", () => {
    expect(readPasted("10,123", MONEY)).toBe("10,123");
    expect(parseDecimalInput(readPasted("10,123", MONEY), 2)).toBeNull();
    expect(parseDecimalInput(readPasted("-10,00", MONEY), 2)).toBeNull();
  });

  it("um texto inteiro no lugar do anterior é lido como colado", () => {
    expect(editNumber("0,00", "1234.56", 7, MONEY).raw).toBe("1234,56");
    expect(editNumber("1.500,00", "10.5", 4, MONEY).raw).toBe("10,5");
  });
});

describe("valor da API", () => {
  it("troca o ponto decimal pela vírgula", () => {
    expect(fromApi("1234.56")).toBe("1234,56");
    expect(fromApi("1500")).toBe("1500");
  });
});
