import { describe, expect, it } from "vitest";

import type { FinanceTransaction } from "./api";
import { isDue, reminderGroups, reminderText, withName } from "./entry-reminders";

const entry = (reminder: string | null, reminder_on: string | null = null) =>
  ({ reminder, reminder_on }) as FinanceTransaction;
const TODAY = "2026-12-29";

describe("lembrete de um lançamento", () => {
  it("diz o motivo e o dia", () => {
    expect(reminderText(entry("Dividir", "2027-01-05"))).toBe("Dividir, em 05/01/2027");
    expect(reminderText(entry("Dividir"))).toBe("Dividir");
    expect(reminderText(entry(null))).toBe("");
  });

  it("separa o de agora, o de depois e o sem dia", () => {
    const items = [entry("a", TODAY), entry("b", "2027-01-01"), entry("c")];
    expect(reminderGroups(items, TODAY).map((g) => [g.title, g.items[0].reminder])).toEqual([
      ["Para agora", "a"],
      ["Mais adiante", "b"],
      ["Sem dia marcado", "c"],
    ]);
    expect(isDue(entry("c"), TODAY)).toBe(false);
  });

  it("a mesma pessoa entra uma vez só", () => {
    expect(withName(["Bia"], " bia ")).toEqual(["Bia"]);
    expect(withName(["Bia"], "Caio  Souza")).toEqual(["Bia", "Caio Souza"]);
    expect(withName(["Bia"], " ")).toEqual(["Bia"]);
  });
});
