import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { DailyAllowance } from "@/lib/daily-allowance";

import { DailyAllowanceView } from "./daily-allowance";

const BASE: DailyAllowance = {
  days: 7,
  end: "2026-12-31",
  net: "2000.00",
  income: { source: "recurring", amount: "0.00", months: 0 },
  fixed: "400.00",
  hasFixed: true,
  contribution: "500.00",
  free: "1100.00",
  perDay: "157.14",
  shortage: null,
};

const markup = (over: Partial<DailyAllowance> = {}, hidden = false) =>
  renderToStaticMarkup(
    <DailyAllowanceView
      allowance={{ ...BASE, ...over }}
      hidden={hidden}
      onEntries={() => undefined}
    />,
  );
const text = (over: Partial<DailyAllowance> = {}, hidden = false) =>
  markup(over, hidden)
    .replace(/<[^>]+>/g, " ")
    .replace(/\u00a0/g, " ")
    .replace(/\s+/g, " ");

describe("quanto dá para gastar por dia (cartão)", () => {
  it("mostra o valor por dia, até quando e o que já está coberto", () => {
    const shown = text();

    expect(shown).toContain("R$ 157,14 por dia até 31/12");
    expect(shown).toContain("São 7 dias, contando hoje.");
    expect(shown).toContain("fecha no zero, com as contas fixas pagas e o aporte feito.");
    expect(shown).not.toContain("Abrir Lançamentos");
    expect(shown).not.toContain("Atenção");
  });

  it("a conta fica fechada e fecha com o valor livre", () => {
    expect(markup()).not.toMatch(/<details[^>]* open/);
    const shown = text();
    for (const part of ["Sobrou até hoje", "R$ 2.000,00", "-R$ 400,00", "-R$ 500,00"]) {
      expect(shown).toContain(part);
    }
    expect(shown).toContain("Livre no mês R$ 1.100,00");
  });

  it("no último dia fala de hoje", () => {
    const shown = text({ days: 1, perDay: "1100.00" });

    expect(shown).toContain("R$ 1.100,00 hoje, o último dia do mês");
    expect(shown).not.toContain("contando hoje");
  });

  it("quando não sobra, diz quanto falta e o que mudaria sem o aporte", () => {
    const shown = text({ perDay: null, free: "-300.00" });

    expect(shown).toContain("Neste mês não sobra para outros gastos.");
    expect(shown).toContain("Faltam R$ 300,00 para o mês fechar no zero.");
    expect(shown).toContain("Sem o aporte de R$ 500,00, sobrariam R$ 200,00.");
    expect(shown).toContain("Falta no mês R$ 300,00");
    expect(text({ perDay: null, free: "-900.00" })).not.toContain("sobrariam");
    expect(text({ perDay: null, free: "0.00" })).toContain("já está todo comprometido");
  });

  it("pede o que falta cadastrar para a conta ficar certa", () => {
    const shown = text({
      income: { source: "average", amount: "1500.00", months: 1 },
      hasFixed: false,
      fixed: "0.00",
    });

    expect(shown).toContain(
      "cadastre o salário e as contas fixas (aluguel, luz, assinaturas) em Recorrentes",
    );
    expect(shown).toContain("Abrir Lançamentos");
    expect(shown).toContain("Média de 1 mês fechado menos o que já entrou");
    expect(shown).toContain("fecha no zero, com o aporte feito.");
    const received = text({ income: { source: "average", amount: "0.00", months: 1 } });
    expect(received).not.toContain("cadastre");
  });

  it("avisa quando o dinheiro em conta não cobre o que vence", () => {
    const shortage = { cash: "1000.00", bills: "400.00", invoices: "800.00" };

    expect(text({ shortage })).toContain(
      "há R$ 1.000,00 e, até 31/12, ainda vencem R$ 800,00 em faturas e R$ 400,00 em contas fixas.",
    );
    expect(
      text({
        shortage: { ...shortage, bills: "0.00" },
        income: { ...BASE.income, amount: "50.00" },
      }),
    ).toContain("R$ 800,00 em faturas, mesmo contando com o que ainda deve entrar.");
  });

  it("com os valores ocultos não mostra nenhum número em reais", () => {
    const shown = text(
      { shortage: { cash: "1000.00", bills: "400.00", invoices: "800.00" } },
      true,
    );

    expect(shown).toContain("•••••");
    expect(shown).not.toContain("R$");
    expect(shown).not.toMatch(/157|1\.100|2\.000|400|800/);
  });
});
