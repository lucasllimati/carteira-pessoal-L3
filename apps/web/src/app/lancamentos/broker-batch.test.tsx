import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { TradeItem } from "@/lib/api";

import { BrokerBatch } from "./broker-batch";

const trade = (id: string, institution: string | null) => ({ id, institution }) as TradeItem;

function render(trades: TradeItem[]) {
  return renderToStaticMarkup(
    <BrokerBatch trades={trades} all={trades} onSaved={() => undefined} />,
  );
}

describe("BrokerBatch", () => {
  it("por padrão preenche só os que estão sem corretora", () => {
    const html = render([trade("a", null), trade("b", "XP"), trade("c", null)]);
    expect(html).toContain("Vale para 3 lançamentos do filtro atual");
    expect(html).toContain("Só nos que estão sem corretora (2)");
    expect(html).toContain("Definir em 2 lançamentos");
    expect(html).not.toContain("Troca a corretora");
  });

  it("com todos sem corretora, não pergunta quais", () => {
    const html = render([trade("a", null)]);
    expect(html).not.toContain("Só nos que estão");
    expect(html).toContain("Definir em 1 lançamento");
  });

  it("com todos já preenchidos, avisa que vai trocar", () => {
    const html = render([trade("a", "XP"), trade("b", "Rico")]);
    expect(html).toContain("Troca a corretora de 2 lançamentos que já têm uma.");
    expect(html).toContain("Definir em 2 lançamentos");
  });
});
