import { describe, expect, it } from "vitest";

import { parseDecimalInput } from "./forms";

// Tabela de entradas do campo numérico: [o que a pessoa digita ou cola, casas, esperado].
describe("parseDecimalInput: tabela de entradas", () => {
  it.each<[string, number, string]>([
    // Padrão brasileiro.
    ["1.234,56", 2, "1234.56"],
    ["1.234.567,89", 2, "1234567.89"],
    ["1234,5", 2, "1234.5"],
    ["0,5", 2, "0.5"],
    ["00,50", 2, "0.50"],
    ["2.500,00", 2, "2500.00"],
    ["10", 0, "10"],
    // Moeda colada junto, com espaço comum ou o espaço fixo que o Intl usa.
    ["R$ 10,00", 2, "10.00"],
    ["R$\u00a01.234,56", 2, "1234.56"],
    ["r$10,5", 2, "10.5"],
    ["US$ 10.50", 2, "10.50"],
    ["  42  ", 2, "42"],
    // Ponto único é decimal (corretoras do exterior), fora do caso ambíguo.
    ["0.125", 8, "0.125"],
    ["0.500", 3, "0.500"],
    ["1234.56", 2, "1234.56"],
    ["1000.000", 3, "1000.000"],
    // Vários pontos sem vírgula são milhar.
    ["1.234.567", 2, "1234567"],
    // Zeros à esquerda saem; o zero sozinho fica.
    ["007", 2, "7"],
    ["000", 2, "0"],
  ])("%j com %i casas vira %j", (text, places, expected) => {
    expect(parseDecimalInput(text, places)).toBe(expected);
  });

  it.each<[string, number]>([
    // Ambíguo: milhar ou decimal? Pede a vírgula em vez de adivinhar.
    ["2.500", 2],
    ["12.345", 8],
    ["999.999", 3],
    ["1.000", 2],
    // Formato americano com vírgula de milhar: recusado, nunca lido como 1,23456.
    ["1,234.56", 2],
    ["US$ 1,234.56", 2],
    // Grupos de milhar errados.
    ["12.34,56", 2],
    ["1.2345,6", 2],
    ["1.234.56", 2],
    // Sem dígito de um dos lados.
    [",5", 2],
    ["5,", 2],
    [".5", 2],
    ["5.", 2],
    // Sinal, espaço de milhar, texto junto e só o símbolo.
    ["-5", 2],
    ["+5", 2],
    ["1 234,56", 2],
    ["10,00 reais", 2],
    ["R$", 2],
    // Mais casas do que o campo aceita.
    ["10,5", 0],
    ["10.5", 0],
    ["0,001", 2],
    ["0.123456789", 8],
  ])("recusa %j com %i casas", (text, places) => {
    expect(parseDecimalInput(text, places)).toBeNull();
  });
});
