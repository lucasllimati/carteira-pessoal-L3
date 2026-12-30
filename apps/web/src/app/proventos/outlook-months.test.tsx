import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { IncomeEventItem } from "@/lib/api";
import { formatMoney } from "@/lib/format";
import { outlookAsset, outlookMonth } from "@/lib/income-projection-fixture";

import { OutlookMonths, type OutlookView, sureLines } from "./outlook-months";

const money = (value: string) => formatMoney(value, "BRL");
const event = {
  id: "1",
  pay_date: "2027-01-15",
  ticker: "HGLG11",
  kind: "rendimento",
  amount: "40.00",
} as IncomeEventItem;
const sure = outlookAsset({
  ticker: "HGLG11",
  recorded: "40.00",
  expected: "40.00",
  low: "40.00",
});
const guess = outlookAsset({ expected: "60.00", low: "20.00", projected: "60.00" });
const JANUARY = outlookMonth("2027-01", sure, guess);

const render = (view: OutlookView, months = [JANUARY], hidden = false) =>
  renderToStaticMarkup(
    <OutlookMonths
      current={[]}
      months={months}
      events={[event]}
      announced={[]}
      view={view}
      currency="BRL"
      hidden={hidden}
    />,
  );

describe("OutlookMonths", () => {
  it("em tudo, cada mês diz quanto é confirmado e quanto é projeção", () => {
    const html = render("all");
    expect(html).toContain(`confirmado ${money("40.00")} · projeção ${money("60.00")}`);
    expect(html).toContain("15/01/2027, Rendimento");
  });

  it("só o confirmado deixa de fora o ativo projetado, e o contrário", () => {
    expect(render("sure")).toContain("HGLG11");
    expect(render("sure")).not.toContain("ITSA4");
    expect(render("guess")).toContain("ITSA4");
    expect(render("guess")).not.toContain("HGLG11");
  });

  it("sem nada na parte escolhida, diz isso", () => {
    expect(render("sure", [outlookMonth("2027-02", guess)])).toContain("Nenhum pagamento");
  });

  it("com os valores ocultos, nenhum número de dinheiro aparece", () => {
    expect(render("all", [JANUARY], true)).not.toMatch(/\d,\d\d/);
  });
});

it("se os pagamentos não fecham com o total do mês, mostra por ativo, sem dia", () => {
  expect(sureLines(JANUARY, "40.00", [{ ...event, amount: "39.00" }], [])).toEqual([
    { key: "HGLG11", ticker: "HGLG11", note: null, amount: "40.00" },
  ]);
});
