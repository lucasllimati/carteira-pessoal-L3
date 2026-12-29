import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { ConfirmProvider } from "@/components/confirm-dialog";
import type { Payable } from "@/lib/api";

import { PayableList } from "./payables-card";

const item: Payable = {
  id: "1",
  who: "Bia",
  note: "Batata",
  amount: "11.99",
  bought_on: "2025-12-20",
  remind_on: "2026-01-05",
  paid_on: null,
  payment: null,
  method: null,
};
const shown = (open: Payable[], paid: Payable[] = [], hidden = false) =>
  renderToStaticMarkup(
    <ConfirmProvider>
      <PayableList
        data={{ open, paid }}
        accounts={[]}
        hidden={hidden}
        onChanged={async () => undefined}
      />
    </ConfirmProvider>,
  )
    .replace(/<[^>]+>/g, " ")
    .replace(/\s+/g, " ");

describe("Você deve", () => {
  it("diz a quem, o quê, quanto e se passou do dia", () => {
    const text = shown([item, { ...item, id: "2", amount: "0.01" }]);
    expect(text).toContain("Bia Batata · comprado em 20/12/2025 Era para pagar em 05/01/2026");
    expect(text).toMatch(/R\$ 12,00/);
    expect(shown([item], [], true)).not.toContain("11,99");
  });

  it("o pago em dinheiro diz que não tem lançamento", () => {
    expect(shown([], [{ ...item, paid_on: "2026-01-02" }])).toContain("sem lançamento ligado");
  });
});
