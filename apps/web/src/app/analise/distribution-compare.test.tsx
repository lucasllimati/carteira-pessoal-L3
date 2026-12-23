import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import type { ClassSlice, Holding, Position, TickerTarget } from "@/lib/api";
import { compareWithTargets } from "@/lib/target-compare";

import { DistributionCard } from "./distribution-card";
import { DistributionCompare } from "./distribution-compare";

vi.mock("@/components/use-asset-profiles", () => ({
  useAssetProfiles: () => ({ state: { kind: "ready", data: [] }, reload: () => undefined }),
}));

const comparison = compareWithTargets(
  [
    { key: "Ações", label: "Ações", amount: "7000.00" },
    { key: "FIIs", label: "FIIs", amount: "3000.00" },
    { key: "BDRs", label: "BDRs", amount: "500.00" },
  ],
  [
    { key: "Ações", label: "Ações", hundredths: 5000 },
    { key: "FIIs", label: "FIIs", hundredths: 4000 },
    { key: "Renda fixa", label: "Renda fixa", hundredths: 1000 },
  ],
);

function render(hidden: boolean, notes: string[] = []) {
  return renderToStaticMarkup(
    <DistributionCompare
      comparison={comparison}
      currency="BRL"
      hidden={hidden}
      subject="tipo"
      valueLabel="Valor atual"
      notes={notes}
    />,
  );
}

describe("DistributionCompare", () => {
  it("mostra as duas roscas, hoje e meta", () => {
    const html = render(false);
    expect(html).toContain("Hoje");
    expect(html).toContain("Meta");
    expect(html).toContain("Hoje, por tipo: Ações");
    expect(html).toContain("Meta, por tipo: Ações 50%, FIIs 40%, Renda fixa 10%");
  });

  it("diz quanto falta ou sobra em palavras, em reais, e o que já está em meta", () => {
    const html = render(false);
    // Total R$ 10.500,00: meta de Ações R$ 5.250,00 (sobra R$ 1.750,00); FIIs R$ 4.200,00 (falta R$ 1.200,00).
    expect(html).toContain("Sobra");
    expect(html).toMatch(/Sobra\s*R\$\s*1\.750,00/);
    expect(html).toMatch(/Falta\s*R\$\s*1\.200,00/);
  });

  it("meta sem posição aparece como linha vazia, e quem não tem meta diz 'sem meta'", () => {
    const html = render(false);
    expect(html).toContain("Renda fixa");
    expect(html).toContain("(sem posição)");
    expect(html).toContain("sem meta");
    expect(html).toContain("Sem meta definida: BDRs.");
  });

  it("a tabela é acessível: legenda, cabeçalhos de coluna e de linha, região rolável", () => {
    const html = render(false);
    expect(html).toContain("<caption");
    expect(html).toContain('scope="col"');
    expect(html).toContain('scope="row"');
    expect(html).toContain('role="region"');
    expect(html).toContain('tabindex="0"');
  });

  it("ocultar valores esconde os reais, mas não as porcentagens", () => {
    const html = render(true);
    expect(html).not.toMatch(/R\$\s*\d/);
    expect(html).toContain("•••••");
    expect(html).toContain("50%");
  });

  it("repete os avisos de quem monta a vista", () => {
    expect(
      render(false, ["Investimentos por valor desta classe ficam de fora da comparação."]),
    ).toContain("ficam de fora da comparação");
  });
});

function position(ticker: string, over: Partial<Position> = {}): Position {
  return {
    ticker,
    name: null,
    quantity: "10",
    average_cost: "10",
    total_cost: "100.00",
    currency: "BRL",
    market_price: null,
    market_value: "100.00",
    asset_class: "fiis",
    ...over,
  } as Position;
}

const classSlice = (asset_class: ClassSlice["asset_class"], target: string | null): ClassSlice => ({
  currency: "BRL",
  asset_class,
  current_value: "100.00",
  total_cost: "100.00",
  weight_pct: "50.00",
  target_pct: target,
  positions: 1,
  target_gap: null,
});

function card(over: {
  classSlices?: ClassSlice[];
  tickerTargets?: TickerTarget[];
  positions?: Position[];
}) {
  const holdings: Holding[] = [];
  return renderToStaticMarkup(
    <DistributionCard
      positions={over.positions ?? [position("AAA11"), position("BBB3", { asset_class: "acoes" })]}
      holdings={holdings}
      classSlices={over.classSlices ?? []}
      tickerTargets={over.tickerTargets ?? []}
      currency="BRL"
      hidden={false}
    />,
  );
}

describe("DistributionCard e a meta", () => {
  it("com metas por tipo, oferece 'Comparar com a meta' (desligado no começo)", () => {
    const html = card({ classSlices: [classSlice("fiis", "50.00"), classSlice("acoes", "50.00")] });
    expect(html).toContain("Comparar com a meta");
    expect(html).toContain('aria-pressed="false"');
    expect(html).not.toContain("Hoje, por tipo");
  });

  it("sem meta definida, diz onde definir em vez de esconder o botão em silêncio", () => {
    const html = card({});
    expect(html).not.toContain("Comparar com a meta");
    expect(html).toContain("Defina as metas em Posições, na aba Balanceamento");
  });
});
