import { describe, expect, it } from "vitest";

import type { Holding } from "./api";
import { balanceUpdates } from "./balance-update";

const base = {
  id: "a",
  name: "CDB",
  currency: "BRL",
  closed: false,
  as_of: null,
  current_value: "1000.00",
} as Holding;
const curve = { value_today: "1100.00" } as Holding["projection"];
const treasury = { value: "1200.00", base_date: "2026-12-24" } as Holding["treasury_quote"];

describe("saldos que o app já sabe", () => {
  it("prefere o preço publicado e marca a taxa como estimativa", () => {
    const { ready } = balanceUpdates(
      [
        { ...base, projection: curve, treasury_quote: treasury },
        { ...base, id: "b", projection: curve },
      ],
      "2026-12-27",
    );
    expect(ready.map((u) => [u.source, u.official, u.value, u.day])).toEqual([
      ["treasury", true, "1200.00", "2026-12-24"],
      ["curve", false, "1100.00", "2026-12-27"],
    ]);
  });

  it("deixa de fora o saldo em dia e o encerrado", () => {
    const found = balanceUpdates(
      [
        { ...base, as_of: "2026-12-20", projection: curve },
        { ...base, closed: true, projection: curve },
      ],
      "2026-12-27",
    );
    expect(found).toEqual({ ready: [], missing: [] });
  });

  it("diz o nome de quem fica sem valor: sem taxa, em dólar ou com preço mais velho que o saldo", () => {
    const { ready, missing } = balanceUpdates(
      [
        { ...base, name: "Cripto" },
        { ...base, name: "Conta em dólar", currency: "USD", projection: curve },
        {
          ...base,
          name: "Tesouro",
          as_of: "2026-11-01",
          treasury_quote: { ...treasury!, base_date: "2026-10-30" },
        },
      ],
      "2026-12-27",
    );
    expect(ready).toEqual([]);
    expect(missing).toEqual(["Cripto", "Conta em dólar", "Tesouro"]);
  });
});
