import { describe, expect, it } from "vitest";

import type { Payable, Receivable } from "./api";
import { balanceOf, coveredBy, methodLabel, payableInput } from "./payables";

const debt = (who: string, amount: string): Payable => ({
  id: `${who}-${amount}`,
  who,
  note: null,
  amount,
  bought_on: null,
  remind_on: null,
  paid_on: null,
  payment: null,
  method: "pix",
});
const credit = (who: string | null, amount: string, currency = "BRL") =>
  ({ who, amount, currency }) as Receivable;

describe("o que devo", () => {
  it("dá o saldo e quem está dos dois lados, sem somar dólar", () => {
    const found = balanceOf(
      [
        credit("Bia", "40.00"),
        credit("Caio", "10.00"),
        credit(null, "5.00"),
        credit("Bia", "9.00", "USD"),
      ],
      [debt("bia", "12.00"), debt("Dora", "3.00")],
    );
    expect(found).toEqual({
      receive: "55.00",
      pay: "15.00",
      net: "40.00",
      both: [{ who: "Bia", receive: "40.00", pay: "12.00", net: "28.00" }],
    });
  });

  it("um pagamento cobre as dívidas até acabar, a última em parte", () => {
    const all = [debt("Bia", "10.00"), debt("Bia", "20.00"), debt("Bia", "5.00")];
    expect(coveredBy(all, "-15.00").map((d) => d.amount)).toEqual(["10.00", "20.00"]);
    expect(coveredBy(all, "-30.00")).toHaveLength(2);
  });

  it("adiar muda só o dia", () => {
    expect(payableInput(debt("Bia", "1.00"), { remind_on: "2027-01-05" })).toMatchObject({
      who: "Bia",
      remind_on: "2027-01-05",
      method: "pix",
    });
    expect(methodLabel("cash")).toBe("Dinheiro");
    expect(methodLabel(null)).toBeNull();
  });
});
