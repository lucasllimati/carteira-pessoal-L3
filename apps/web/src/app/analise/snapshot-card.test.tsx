import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { Snapshot } from "@/lib/api";

import { SnapshotComparison } from "./snapshot-card";

const NONE = { quantity: "0", value: "0.00", at_cost: false };
const DATA: Snapshot = {
  currency: "BRL",
  quotes_requested: true,
  day: "2025-12-31",
  today: "2026-12-16",
  assets: [
    {
      ticker: "ITSA4",
      asset_class: "acoes",
      then: { quantity: "100", value: "1000.00", at_cost: false },
      now: { quantity: "150", value: "1500.00", at_cost: false },
    },
    {
      ticker: "MXRF11",
      asset_class: "fiis",
      then: NONE,
      now: { quantity: "50", value: "500.00", at_cost: true },
    },
  ],
};
const html = (data: Snapshot, hidden = false) =>
  renderToStaticMarkup(
    <SnapshotComparison data={data} assetClass={null} hidden={hidden} />,
  ).replace(/\u00a0/g, " ");

describe("SnapshotComparison", () => {
  it("mostra as classes, o total, quem entrou e quem mudou de quantidade", () => {
    const page = html(DATA);

    for (const text of [
      "31/12/2025",
      "R$ 2.000,00",
      "75,00%",
      "1 → 2 ativos",
      "MXRF11",
      "100 → 150",
      "1 ativo sem preço numa das datas entra pelo custo",
    ])
      expect(page).toContain(text);
  });

  it("com valores ocultos, nenhum valor, quantidade ou percentual aparece", () => {
    expect(html(DATA, true)).not.toMatch(/R\$ \d|75,00|100 →|→ 150/);
  });

  it("sem ativos na data, diz isso em vez de uma tabela vazia", () => {
    const page = html({ ...DATA, assets: [DATA.assets[1]!] });

    expect(page).toContain("ainda não tinha ativos");
    expect(page).not.toContain("<table");
  });
});
