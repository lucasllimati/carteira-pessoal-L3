import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { Loan, LoanSimulation } from "@/lib/api";

import { PrepayResult } from "./loan-details";
import { LoanList } from "./loans-tab";

const LOAN: Loan = {
  id: "a",
  name: "Carro",
  method: "sac",
  amount: "12000.00",
  rate_pct: "1",
  rate_period: "month",
  months: 12,
  first_due: "2026-11-01",
  balance_informed: null,
  balance_on: null,
  paid: 2,
  balance: "10000.00",
  interest_paid: "230.00",
  interest_left: "550.00",
  next_payment: "1100.00",
  next_due: "2027-01-01",
  last_due: "2027-10-01",
  yearly_pct: "12.68",
};
const RESULT: LoanSimulation = {
  shorter: { months: 8, payment: "1080.00", interest: "360.00", interest_saved: "190.00" },
  lighter: { months: 10, payment: "880.00", interest: "440.00", interest_saved: "110.00" },
};
const text = (node: React.ReactElement) =>
  renderToStaticMarkup(node)
    .replace(/<[^>]+>/g, " ")
    .replace(/\u00a0/g, " ")
    .replace(/\s+/g, " ");
const list = (loans: Loan[], hidden = false) =>
  text(
    <LoanList
      loans={loans}
      hidden={hidden}
      adding={false}
      onAdding={() => {}}
      onChanged={async () => {}}
    />,
  );

describe("dívidas e financiamentos", () => {
  it("mostra o que falta pagar e até quando", () => {
    const shown = list([LOAN]);

    expect(shown).toContain("Ainda deve R$ 10.000,00");
    expect(shown).toContain("2 de 12 parcelas · faltam 10 meses, até outubro de 2027");
    expect(shown).toContain("Próxima parcela, 01/01/2027 R$ 1.100,00");
    expect(shown).toContain("1% ao mês");
  });

  it("vazia, explica para que serve e oferece o cadastro", () => {
    const shown = list([]);

    expect(shown).toContain("se vale adiantar parcelas");
    expect(shown).toContain("Adicionar dívida");
  });

  it("oculta, não mostra valor, taxa nem ação que os revele", () => {
    const shown = list([LOAN], true);

    expect(shown).not.toMatch(/\d,\d\d|1%/);
    expect(shown).not.toContain("Vale adiantar?");
  });

  it("terminada, não pede parcela", () => {
    const shown = list([{ ...LOAN, paid: 12, next_payment: null, next_due: null }]);

    expect(shown).toContain("Tudo pago");
    expect(shown).toContain("Terminou em outubro de 2027");
    expect(shown).not.toContain("Vale adiantar?");
  });
});

describe("vale adiantar?", () => {
  const result = (invest: string | null, simulation = RESULT) =>
    text(<PrepayResult loan={LOAN} result={simulation} invest={invest} />);

  it("compara os dois jeitos e o investimento", () => {
    expect(result("10")).toContain("Acaba 2 meses antes");
    expect(result("10")).toContain("Próxima parcela cai para R$ 880,00");
    expect(result("10")).toContain("É mais do que o investimento");
    expect(result("15")).toContain("O investimento que você informou rende mais");
    expect(result(null)).not.toContain("investimento que você informou");
  });

  it("quitando, diz só os juros que deixam de existir", () => {
    const done = { months: 0, payment: "0.00", interest: "0.00", interest_saved: "550.00" };

    expect(result(null, { shorter: done, lighter: done })).toContain(
      "Quita a dívida e deixa de pagar R$ 550,00",
    );
  });
});
