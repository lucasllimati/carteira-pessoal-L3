import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import type { CurrencyCode } from "@/lib/format";

import { type MoneyChoice, type MoneyView, useMoneyView } from "./use-money-view";

const provider = vi.hoisted(() => ({ dollar: null as { rate: string; date: string } | null }));
vi.mock("./portfolio-provider", () => ({ usePortfolio: () => provider }));

function read(currencies: CurrencyCode[], rate: string | null, choice: MoneyChoice = "ALL") {
  provider.dollar = rate === null ? null : { rate, date: "2026-12-24" };
  const found: MoneyView[] = [];
  function Probe() {
    found.push(useMoneyView(currencies, [choice, () => undefined]));
    return null;
  }
  renderToStaticMarkup(<Probe />);
  return found[0];
}

describe("useMoneyView", () => {
  it("com as duas moedas, abre em Tudo, somando em reais pela PTAX", () => {
    const view = read(["BRL", "USD"], "5.4321");
    expect(view).toMatchObject({ all: true, currency: "BRL", rate: "5.4321", value: "ALL" });
    expect(view.options).toEqual(["ALL", "BRL", "USD"]);
    expect(view.note).toContain("24/12/2026");
  });

  it("escolher uma moeda não converte nada", () => {
    expect(read(["BRL", "USD"], "5.4321", "USD")).toMatchObject({
      all: false,
      currency: "USD",
      rate: null,
      note: null,
    });
  });

  it("com uma moeda só, não há filtro nem conversão", () => {
    expect(read(["USD"], "5.4321")).toMatchObject({
      all: false,
      currency: "USD",
      options: ["USD"],
    });
  });

  it("sem cotação, não soma e diz o motivo", () => {
    const view = read(["BRL", "USD"], null);
    expect(view).toMatchObject({ all: false, currency: "BRL", options: ["BRL", "USD"] });
    expect(view.note).toContain("Sem a cotação do dólar");
  });
});
