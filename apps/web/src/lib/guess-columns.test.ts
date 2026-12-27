import { expect, it } from "vitest";

import { guessColumns } from "./guess-columns";

it("reconhece as colunas de uma planilha de gastos, cada uma uma vez só", () => {
  const headers = [
    "Data da compra",
    "Descrição",
    "Loja / Plataforma",
    "Categoria",
    "Subcategoria",
    "Valor da compra",
    "Parcela",
    "Total de parcelas",
  ];
  expect(guessColumns(headers)).toEqual({
    date: "Data da compra",
    description: "Descrição",
    title: "Loja / Plataforma",
    category: "Categoria",
    subcategory: "Subcategoria",
    amount: "Valor da compra",
    installment: "Parcela",
    installments: "Total de parcelas",
  });
});

it("com débito e crédito separados, e sem inventar o que não conhece", () => {
  expect(guessColumns(["Dia", "Histórico", "Débito", "Crédito", "Xpto"])).toEqual({
    date: "Dia",
    description: "Histórico",
    debit: "Débito",
    credit: "Crédito",
  });
  expect(guessColumns(["A", "B"])).toEqual({});
});
