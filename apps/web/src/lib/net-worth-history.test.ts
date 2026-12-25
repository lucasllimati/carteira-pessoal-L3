import { describe, expect, it } from "vitest";

import type { NetWorthPoint } from "@/lib/api";
import {
  lateSources,
  netWorthBridge,
  netWorthChange,
  netWorthColumns,
} from "@/lib/net-worth-history";

const point = (month: string, total: string, cards = "0.00"): NetWorthPoint => ({
  month,
  invested: "500.00",
  holdings: "100.00",
  accounts: "50.00",
  cards,
  total,
});

describe("netWorthColumns", () => {
  it("draws a negative total below the axis", () => {
    const [up, down] = netWorthColumns(
      [point("2026-10", "650.00"), point("2026-11", "-20.00", "-670.00")],
      false,
    );
    expect(up.values).toEqual([650, 0]);
    expect(down.values).toEqual([0, 20]);
    expect(down.title).toBe("novembro de 2026");
    expect(down.extras).toHaveLength(4);
  });

  it("hides every amount when values are hidden", () => {
    const [column] = netWorthColumns([point("2026-10", "650.00")], true);
    for (const text of [...column.texts, ...(column.extras ?? [])]) {
      expect(text).not.toMatch(/\d/);
    }
  });
});

describe("netWorthChange", () => {
  it("compares the last month with the one before and with the first", () => {
    expect(
      netWorthChange([
        point("2026-09", "100.00"),
        point("2026-10", "90.10"),
        point("2026-11", "120.30"),
      ]),
    ).toEqual({ month: "30.20", period: "20.30", since: "2026-09" });
  });

  it("needs two months", () => {
    expect(netWorthChange([point("2026-11", "1.00")])).toBeNull();
  });
});

describe("lateSources", () => {
  const bare = (month: string, extra: Partial<NetWorthPoint>): NetWorthPoint => ({
    month,
    invested: "0.00",
    holdings: "0.00",
    accounts: "0.00",
    cards: "0.00",
    total: "0.00",
    ...extra,
  });

  it("aponta o que entrou depois do primeiro mês e ignora o que já estava lá", () => {
    const points = [
      bare("2026-09", { invested: "500.00" }),
      bare("2026-10", { invested: "500.00" }),
      bare("2026-11", { invested: "500.00", accounts: "200.00" }),
    ];

    expect(lateSources(points)).toEqual([{ label: "contas", month: "2026-11" }]);
  });

  it("não acusa nada quando tudo já existia no começo", () => {
    expect(lateSources([bare("2026-10", { accounts: "10.00" })])).toEqual([]);
  });
});

describe("netWorthBridge", () => {
  const last: NetWorthPoint = {
    month: "2026-11",
    invested: "1000.00",
    holdings: "500.00",
    accounts: "300.00",
    cards: "-100.00",
    total: "1700.00",
  };

  it("liga o histórico ao estimado: tira contas e cartões e põe a valorização", () => {
    const bridge = netWorthBridge(last, {
      currency: "BRL",
      current_value: "1200.00",
      total_cost: "1000.00",
      net_worth: "1700.00",
    });

    expect(bridge?.rows.map((r) => r.amount)).toEqual(["-200.00", "200.00"]);
    // 1700 − 200 + 200 = 1700: nada sobra.
    expect(bridge?.other).toBe("0.00");
  });

  it("mostra o que sobra quando algo mais difere (conta arquivada, por exemplo)", () => {
    const bridge = netWorthBridge(last, {
      currency: "BRL",
      current_value: "1000.00",
      total_cost: "1000.00",
      net_worth: "1550.00",
    });

    expect(bridge?.other).toBe("50.00");
  });

  it("diz quanto é a reserva, que o histórico conta e o investido não", () => {
    const summary = {
      currency: "BRL" as const,
      current_value: "1200.00",
      total_cost: "1000.00",
      net_worth: "1300.00",
    };

    const bridge = netWorthBridge(last, summary, "400.00");

    expect(bridge?.rows).toContainEqual({
      label: "Reserva de emergência (o investido não conta)",
      amount: "-400.00",
    });
    // 1700 − 200 − 400 + 200 = 1300: nada sobra.
    expect(bridge?.other).toBe("0.00");
    expect(netWorthBridge(last, summary, "0.00")?.rows).toHaveLength(2);
  });

  it("só vale em reais", () => {
    expect(
      netWorthBridge(last, {
        currency: "USD",
        current_value: "1.00",
        total_cost: "1.00",
        net_worth: "1.00",
      }),
    ).toBeNull();
  });
});
