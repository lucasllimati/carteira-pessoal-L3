import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";

import type { Loan } from "@/lib/api";

import { LoanOrderCard } from "./loan-order-card";

const loan = (name: string, balance: string, rate_pct: string, next_payment: string) =>
  ({
    id: name,
    name,
    balance,
    rate_pct,
    next_payment,
    method: "price",
    rate_period: "month",
  }) as Loan;
const html = (loans: Loan[], hidden = false) =>
  renderToStaticMarkup(<LoanOrderCard loans={loans} hidden={hidden} />);
const dear = loan("Cartão", "5000.00", "8", "500.00");
const small = loan("Celular", "800.00", "1", "50.00");

it("diz qual é a mais barata e quanto custa preferir a menor", () => {
  const text = html([small, dear]).replace(/<[^>]+>/g, "");
  expect(text).toMatch(/Começar por Cartão é o mais barato\. Começar por Celular/);
  expect(text).toMatch(/a mais de juros/);
});

it("com uma dívida só ou valores ocultos, não aparece", () => {
  expect(html([dear])).toBe("");
  expect(html([small, dear], true)).toBe("");
});
