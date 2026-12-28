import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { BankBoxes, Holding } from "@/lib/api";

import { BoxesSummary } from "./boxes-card";

const box = {
  id: "b",
  name: "Viagem",
  description: "Passagens de julho",
  current_value: "1000.00",
  as_of: "2026-12-01",
  is_emergency_reserve: false,
  indexer: { kind: "cdi", rate: "100" },
  projection: { value_today: "1010.00", at_maturity: null, annual_pct: null },
} as Holding;
const bank: BankBoxes = {
  cdi_pct: "100",
  gross: "1500.00",
  net: "1480.00",
  deposits: 3,
  seen_at: "2026-12-28T12:00:00Z",
};
const nothing = async () => {};
const shown = (boxes: Holding[], groups: BankBoxes[], hidden = false) =>
  renderToStaticMarkup(
    <BoxesSummary
      boxes={boxes}
      bank={groups}
      hidden={hidden}
      onOpen={() => {}}
      onRead={nothing}
      onUse={nothing}
    />,
  )
    .replace(/<[^>]+>/g, " ")
    .replace(/\s+/g, " ");

describe("cartão das caixinhas", () => {
  it("mostra o valor de hoje, a descrição e o que falta para bater com o banco", () => {
    const text = shown([box], [bank]);
    expect(text).toMatch(/Viagem R\$\s1\.010,00 Passagens de julho/);
    expect(text).toMatch(/você informou R\$\s1\.000,00 em 01\/12\/2026/);
    expect(text).toMatch(/3 depósitos.*faltam R\$\s490,00.*Usar este saldo em Viagem/);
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
