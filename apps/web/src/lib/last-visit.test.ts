import { describe, expect, it } from "vitest";

import { nextVisit, sinceLastVisit } from "./last-visit";

describe("nextVisit", () => {
  it("a primeira visita só guarda o dia", () => {
    expect(nextVisit(null, "2026-03-10")).toEqual({ since: null, save: "|2026-03-10" });
  });
  it("num dia novo compara com o anterior, e recarregar no mesmo dia mantém", () => {
    const next = nextVisit("|2026-03-01", "2026-03-10");
    expect(next).toEqual({ since: "2026-03-01", save: "2026-03-01|2026-03-10" });
    expect(nextVisit(next.save, "2026-03-10")).toEqual(next);
  });
  it("texto estragado ou data no futuro não quebra", () => {
    expect(nextVisit("lixo", "2026-03-10").since).toBeNull();
    expect(nextVisit("|2027-01-01", "2026-03-10").since).toBeNull();
  });
});

describe("sinceLastVisit", () => {
  const event = (pay_date: string, ticker: string, amount: string) => ({
    pay_date,
    ticker,
    amount,
    currency: "BRL" as const,
  });
  const invoice = {
    card_id: "1",
    card_name: "Nubank",
    month: "2026-03",
    closing: "2026-03-05",
    due: "2026-03-12",
    total: "300.00",
    paid: "0.00",
    status: "closed" as const,
    currency: "BRL" as const,
  };
  const sources = {
    events: [
      event("2026-03-01", "ITSA4", "9.00"), // já tinha visto
      event("2026-03-02", "ITSA4", "10.00"),
      event("2026-03-10", "HGLG11", "5.00"),
      event("2026-03-11", "HGLG11", "7.00"), // ainda não caiu
    ],
    invoices: [invoice, { ...invoice, closing: "2026-04-05" }],
  };
  it("conta só o que aconteceu entre as duas visitas", () => {
    const lines = sinceLastVisit(sources, "2026-03-01", "2026-03-10", false);
    expect(lines).toHaveLength(2);
    expect(lines[0]).toMatch(/^2 proventos caíram: R\$\s15,00 \(ITSA4, HGLG11\)$/);
    expect(lines[1]).toMatch(/^Fatura Nubank fechou em R\$\s300,00, vence em 12\/03\/2026$/);
  });
  it("com os valores ocultos, não escreve número", () => {
    expect(sinceLastVisit(sources, "2026-03-01", "2026-03-10", true).join()).not.toMatch(/\d,\d\d/);
  });
});
