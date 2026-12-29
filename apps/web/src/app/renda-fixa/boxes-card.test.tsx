import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { BankBoxes, Holding } from "@/lib/api";

import { BoxesSummary } from "./boxes-card";

const box = {
  id: "b",
  name: "Viagem",
  description: "Passagens de julho",
  current_value: "1000.00",
  yield_amount: "25.00",
  institution: "Nubank",
  as_of: "2026-12-01",
  is_emergency_reserve: false,
  indexer: { kind: "cdi", rate: "100" },
  projection: { value_today: "1010.00", at_maturity: null, annual_pct: null },
} as Holding;
const bank: BankBoxes = {
  bank: "Nubank",
  cdi_pct: "100",
  gross: "1500.00",
  net: "1480.00",
  deposits: 3,
  seen_at: "2026-12-28T12:00:00Z",
};
const nothing = async () => {};
const shown = (boxes: Holding[], groups: BankBoxes[], hidden = false, byHand = false) =>
  renderToStaticMarkup(
    <BoxesSummary
      boxes={boxes}
      bank={groups}
      hidden={hidden}
      byHand={byHand}
      onOpen={() => {}}
      onDetail={() => {}}
      onRead={nothing}
    />,
  )
    .replace(/<[^>]+>/g, " ")
    .replace(/\s+/g, " ");

describe("cartão das caixinhas", () => {
  it("mostra o valor de hoje, a descrição e o que falta para bater com o banco", () => {
    const text = shown([box], [bank]);
    expect(text).toMatch(/Viagem R\$\s1\.010,00 Passagens de julho/);
    expect(text).toMatch(/R\$\s1\.000,00 sem a estimativa, último saldo em 01\/12\/2026/);
    expect(text).toMatch(/3 depósitos.*faltam R\$\s490,00.*Usar este saldo em Viagem/);
  });

  it("só à mão: o total do banco some e dá para voltar; dividir continua", () => {
    const text = shown([box], [bank], false, true);
    expect(text).not.toContain("3 depósitos");
    expect(text).toContain("Comparar com o banco");
    expect(text).toContain("Dividir em caixinhas : Viagem");
    expect(shown([box], [bank])).toContain("Cuidar só à mão");
  });

  it("mostra quanto rendeu até hoje e abre o histórico", () => {
    expect(shown([box], [])).toMatch(/Rendeu.*35,00.*Ver histórico de Viagem/);
  });

  it("o que está no banco e ainda não tem nome vira caixinha", () => {
    expect(shown([], [bank])).toContain("Acompanhar como caixinha (100% do CDI)");
    expect(shown([box], [bank])).toContain("Criar outra com o que falta");
    expect(shown([], [bank], true)).not.toContain("Acompanhar como caixinha");
  });

  it("separa por banco, e a de outro não entra na conta do Nubank", () => {
    const text = shown([box, { ...box, id: "x", name: "Cofrinho", institution: "BTG" }], [bank]);
    expect(text).toMatch(/Nubank R\$\s1\.010,00 Viagem.*BTG R\$\s1\.010,00 Cofrinho/);
    expect(text).toMatch(/faltam R\$\s490,00/);
  });

  it("com duas da mesma taxa, o app não escolhe em qual pôr", () => {
    const text = shown([box, { ...box, id: "c" }], [bank]);
    expect(text).toMatch(/suas caixinhas têm R\$\s520,00 a mais/);
    expect(text).not.toContain("Usar este saldo");
  });

  it("oculto, nenhum valor nem conclusão; sem nada, diz como começar", () => {
    expect(shown([box], [bank], true)).not.toMatch(/1\.0|1\.5|490|faltam/);
    expect(shown([], [])).toContain("Crie a primeira");
  });
});
