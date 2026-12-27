import { describe, expect, it } from "vitest";

import type { ImportSummary } from "./api";
import { statementReminder } from "./statement-reminder";

const file = (created_at: string, source: ImportSummary["source"] = "b3_movimentacao") =>
  ({ id: created_at, source, file_name: "x", created_at }) as ImportSummary;

describe("lembrete do extrato da B3", () => {
  it("no começo do mês, diz o período que falta", () => {
    const found = statementReminder([file("2026-12-05T15:00:00Z")], "2027-01-03");
    expect(found?.text).toContain("de 05/12/2026 a 02/01/2027");
  });

  it("some depois de importar, depois do dia 10 e para quem nunca importou da B3", () => {
    const old = file("2026-12-05T15:00:00Z");
    expect(statementReminder([old, file("2027-01-02T15:00:00Z")], "2027-01-03")).toBeNull();
    expect(statementReminder([old], "2027-01-11")).toBeNull();
    expect(statementReminder([file("2026-12-05T15:00:00Z", "template_csv")], "2027-01-03")).toBe(
      null,
    );
  });
});
