import { describe, expect, it } from "vitest";

import type { Holding } from "@/lib/api";
import { byInstitution, NO_INSTITUTION } from "@/lib/institutions";

const holding = (name: string, value: string, institution: string | null, extra = {}) =>
  ({
    name,
    current_value: value,
    institution,
    currency: "BRL",
    closed: false,
    ...extra,
  }) as Holding;

const account = (institution: string, balance: string, extra = {}) => ({
  institution,
  kind: "checking",
  balance,
  currency: "BRL",
  archived: false,
  ...extra,
});

describe("byInstitution", () => {
  it("soma contas e investimentos da mesma instituição, mesmo com grafia diferente", () => {
    const rows = byInstitution(
      [holding("CDB A", "3000.00", "INTER"), holding("CDB B", "1000.00", "Itaú")],
      [account("inter", "1000.00")],
    );

    expect(rows.map((r) => [r.name, r.total, r.share])).toEqual([
      ["INTER", "4000.00", "80.0"],
      ["Itaú", "1000.00", "20.0"],
    ]);
    expect(rows[0].parts.map((p) => p.label)).toEqual(["CDB A", "Conta"]);
  });

  it("deixa de fora dívida, cartão, arquivado, encerrado e outra moeda", () => {
    const rows = byInstitution(
      [
        holding("Fechado", "10.00", "X", { closed: true }),
        holding("Dólar", "10.00", "X", { currency: "USD" }),
      ],
      [
        account("inter", "-50.00"),
        account("inter", "100.00", { kind: "credit_card" }),
        account("inter", "100.00", { archived: true }),
      ],
    );

    expect(rows).toEqual([]);
  });

  it("agrupa o que não tem instituição", () => {
    const rows = byInstitution([holding("Tesouro", "500.00", null)], []);

    expect(rows[0].name).toBe(NO_INSTITUTION);
  });
});
