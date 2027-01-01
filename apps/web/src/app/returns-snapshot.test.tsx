import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { PortfolioReturns } from "@/lib/api";

import { Gains, WhyItDiffers } from "./returns-snapshot";

describe("WhyItDiffers", () => {
  it("names each reason the two results do not match", () => {
    const html = renderToStaticMarkup(<WhyItDiffers />);

    for (const reason of ["já vendeu", "primeiro dia", "Bonificação", "dólar"]) {
      expect(html).toContain(reason);
    }
  });
});

describe("Gains", () => {
  const data = (over: Partial<PortfolioReturns>) =>
    ({
      points: [{ date: "2026-01-02" }],
      months: [],
      years: [],
      totals: { portfolio: "10.00", cdi: "8.00" },
      period_gain: { gain: "100.00", income: "20.00" },
      fx_missing: false,
      ...over,
    }) as unknown as PortfolioReturns;
  const render = (state: Parameters<typeof Gains>[0]["state"]) =>
    renderToStaticMarkup(<Gains state={state} hidden={false} reload={async () => undefined} />);

  it("erro aparece como erro, com o motivo e tentar de novo", () => {
    const html = render({ kind: "error", message: "Servidor ocupado.", offline: false });
    expect(html).toContain("Servidor ocupado.");
    expect(html).toContain("Tentar de novo");
  });

  it("sem o dólar, mostra a parte em reais e avisa", () => {
    const html = render({ kind: "ready", data: data({ fx_missing: true }) });
    expect(html).toContain("Só a parte em reais");
    expect(html).toContain("100,00");
  });

  it("mostra os três períodos, em reais e em %, com o CDI", () => {
    const html = render({ kind: "ready", data: data({}) });
    for (const text of ["Este mês", "Este ano", "Desde o início", "Em reais", "Em %"]) {
      expect(html).toContain(text);
    }
    expect(html).toContain("+10,00%");
    expect(html).toContain("+8,00%");
    expect(html).toContain("20,00 em proventos");
    // Mês e ano sem ponto na série dizem isso, em vez de mostrar outro período.
    expect(html.match(/sem dado ainda/g)).toHaveLength(2);
  });

  it("sem histórico, diz isso", () => {
    const html = render({ kind: "ready", data: data({ points: [], period_gain: null }) });
    expect(html).toContain("Sem histórico de preços");
  });
});
