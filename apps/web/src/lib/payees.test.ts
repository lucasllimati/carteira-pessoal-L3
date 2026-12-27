import { expect, it } from "vitest";

import type { FinanceTransaction } from "./api";
import { payees } from "./payees";

const tx = (description: string, amount: string, over: Partial<FinanceTransaction> = {}) =>
  ({
    description,
    amount,
    currency: "BRL",
    transfer_id: null,
    category_id: null,
    reimbursed: "0.00",
    own_share: null,
    title: null,
    ...over,
  }) as FinanceTransaction;

it("soma por lugar só o que é gasto da pessoa, do maior para o menor", () => {
  const rows = payees(
    [
      tx("Compra no débito - PADARIA AZUL", "-10.00"),
      tx("Padaria Azul 12/11", "-15.50"),
      tx("Amazon", "-300.00", { title: "Aspirador", own_share: "100.00" }),
      tx("Aplicação RDB", "-900.00", { category_id: "box" }),
      tx("Pagamento de fatura", "-700.00", { transfer_id: "t" }),
      tx("Salário", "5000.00"),
      tx("Feira", "-20.00", { reimbursed: "20.00" }),
    ],
    new Set(["box"]),
  );
  expect(rows.map((r) => [r.name, r.total, r.count, r.width])).toEqual([
    ["Amazon", "100.00", 1, 100],
    ["Padaria Azul", "25.50", 2, 25.5],
  ]);
});
