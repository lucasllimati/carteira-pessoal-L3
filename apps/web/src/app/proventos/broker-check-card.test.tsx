import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";

import type { BrokerCredits } from "@/lib/api";

import { BrokerCheck } from "./broker-check-card";

const data: BrokerCredits = {
  credits: [
    {
      transaction_id: "a",
      account_id: "c",
      ticker: "ITSA4",
      kind: "jcp",
      reimbursement: false,
      paid_on: "2026-12-07",
      amount: "28.50",
      quantity: "100",
      status: "estimated",
      recorded: "30.00",
    },
  ],
  absent: [
    {
      ticker: "MXRF11",
      kind: "rendimento",
      reimbursement: false,
      pay_date: "2026-12-15",
      amount: "10.00",
      estimated: false,
    },
  ],
  since: "2026-12-07",
  loose: 2,
};
const html = (hidden: boolean) =>
  renderToStaticMarkup(
    <BrokerCheck
      data={data}
      hidden={hidden}
      busy={false}
      onRegister={() => {}}
      onArrange={() => {}}
    />,
  );

it("mostra o esperado, o que caiu, o que faltou e o que dá para fazer", () => {
  for (const part of [
    "Lançar 1 provento com o valor que caiu",
    "Era estimado",
    "2 de 2",
    "Não caiu",
    "28,50",
    "30,00",
    "2 lançamentos da corretora sem categoria",
    "Organizar",
  ]) {
    expect(html(false)).toContain(part);
  }
});

it("com os valores ocultos, nenhum número aparece", () => {
  expect(html(true)).not.toMatch(/28,50|30,00|10,00/);
});
