import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { PriceRise, RepeatedCharge } from "@/lib/api";

import { ChargeAlerts, YearFeesNote } from "./charge-alerts";

const RISE: PriceRise = {
  pattern: "STREAMING",
  category_id: null,
  usual: "39.90",
  amount: "44.90",
  every_months: 1,
  month: "2026-12",
};
const REPEAT: RepeatedCharge = {
  pattern: "ACADEMIA",
  category_id: null,
  amount: "99.00",
  count: 2,
  month: "2026-12",
  days: [5, 9],
  refunded: 0,
};

const text = (node: React.ReactElement) =>
  renderToStaticMarkup(node)
    .replace(/<[^>]+>/g, " ")
    .replace(/\u00a0/g, " ")
    .replace(/\s+/g, " ");

describe("cobranças para conferir", () => {
  it("sem nada para avisar, não aparece", () => {
    expect(renderToStaticMarkup(<ChargeAlerts rises={[]} repeated={[]} hidden={false} />)).toBe("");
  });

  it("diz quanto subiu e quanto custava", () => {
    const shown = text(<ChargeAlerts rises={[RISE]} repeated={[]} hidden={false} />);

    expect(shown).toContain("ficou R$ 5,00 mais caro");
    expect(shown).toContain("Veio R$ 44,90 em dezembro de 2026; antes custava em média R$ 39,90.");
    const yearly = { ...RISE, every_months: 12 };
    expect(text(<ChargeAlerts rises={[yearly]} repeated={[]} hidden={false} />)).toContain(
      "no ano anterior foi R$ 39,90",
    );
  });

  it("diz quantas vezes e em que dias a cobrança veio", () => {
    const shown = text(<ChargeAlerts rises={[]} repeated={[REPEAT]} hidden={false} />);

    expect(shown).toContain("2 cobranças de R$ 99,00");
    expect(shown).toContain("nos dias 5 e 9.");
    const sameDay = { ...REPEAT, days: [5, 5] };
    expect(text(<ChargeAlerts rises={[]} repeated={[sameDay]} hidden={false} />)).toContain(
      "no dia 5.",
    );
    const refunded = { ...REPEAT, days: [5, 9, 12], refunded: 1 };
    expect(text(<ChargeAlerts rises={[]} repeated={[refunded]} hidden={false} />)).toContain(
      "nos dias 5, 9 e 12, já sem 1 estornada.",
    );
  });

  it("com os valores ocultos não mostra dinheiro", () => {
    expect(text(<ChargeAlerts rises={[RISE]} repeated={[REPEAT]} hidden />)).not.toContain("R$");
  });
});

describe("juros, tarifas e IOF do ano", () => {
  const fees = {
    year: 2026,
    fees: "55.00",
    iof: "3.50",
    interest: "100.00",
    count: 6,
    top: [
      { name: "ENCARGOS ROTATIVO", amount: "100.00" },
      { name: "TARIFA PACOTE", amount: "55.00" },
    ],
  };

  it("soma tudo, mostra cada um e o que mais pesou", () => {
    const shown = text(<YearFeesNote fees={fees} hidden={false} />);

    expect(shown).toContain("Juros, tarifas e IOF em 2026");
    expect(shown).toContain("R$ 158,50");
    expect(shown).toContain("R$ 100,00 em juros e multas, R$ 55,00 em tarifas e R$ 3,50 em IOF.");
    expect(text(<YearFeesNote fees={fees} hidden />)).not.toContain("R$");
  });

  it("sem nenhum lançamento, não aparece", () => {
    expect(renderToStaticMarkup(<YearFeesNote fees={{ ...fees, count: 0 }} hidden={false} />)).toBe(
      "",
    );
  });
});
