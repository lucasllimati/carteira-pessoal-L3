import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { IncomeCheckedMonth, IncomeOutlookMonth } from "@/lib/api";
import { formatMoney } from "@/lib/format";
import { outlookAsset, outlookMonth } from "@/lib/income-projection-fixture";

import { OutlookCard } from "./outlook-card";

const money = (value: string) => formatMoney(value, "BRL");
const sure = outlookAsset({
  ticker: "HGLG11",
  announced: "40.00",
  expected: "40.00",
  low: "40.00",
  projected: "50.00",
});
const guessed = outlookAsset({
  expected: "60.00",
  low: "20.00",
  projected: "60.00",
  projected_low: "20.00",
  eventual: "500.00",
});
const CHECKED: IncomeCheckedMonth[] = [
  {
    month: "2026-11",
    currency: "BRL",
    projected: "100.00",
    low: "80.00",
    received: "110.00",
    assets: [{ ticker: "HGLG11", projected: "100.00", low: "80.00", received: "110.00" }],
  },
];

const render = (outlook: IncomeOutlookMonth[], hidden = false) =>
  renderToStaticMarkup(
    <OutlookCard
      outlook={outlook}
      thisMonth={[]}
      checked={CHECKED}
      events={[]}
      announced={[]}
      currency="BRL"
      today="2026-12-25"
      hidden={hidden}
    />,
  );

describe("OutlookCard", () => {
  it("vai da projeção pessimista à normal, com o eventual fora da soma", () => {
    const html = render([outlookMonth("2027-01", sure), outlookMonth("2027-02", guessed)]);

    expect(html).toContain(`${money("60.00")} a ${money("100.00")}`);
    expect(html).toContain(money("500.00"));
    expect(html).not.toContain(money("600.00"));
  });

  it("mostra um valor só quando tudo já é certo", () => {
    expect(render([outlookMonth("2027-01", sure)])).not.toContain(`${money("40.00")} a `);
  });

  it("abre por ativo e compara o anunciado com a projeção", () => {
    const html = render([outlookMonth("2027-01", sure, guessed)]);

    expect(html).toContain("HGLG11");
    expect(html).toContain(`projetava ${money("50.00")}`);
    expect(html).toContain("Eventual");
  });

  it("confere os meses fechados com o que caiu", () => {
    const html = render([outlookMonth("2027-01", sure)]);

    expect(html).toContain("Projetado e o que caiu");
    expect(html).toContain("+10,00%");
  });

  it("com os valores ocultos, nenhum número de dinheiro aparece", () => {
    const html = render([outlookMonth("2027-01", sure, guessed)], true);

    expect(html).not.toMatch(/\d,\d\d/);
  });
});
