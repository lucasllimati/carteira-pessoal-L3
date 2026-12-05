import { describe, expect, it } from "vitest";

import { backupWarning } from "./backup";

const NOW = new Date("2026-12-20T12:00:00Z");

describe("backupWarning", () => {
  it("avisa quando o último tem mais de 7 dias ou não existe", () => {
    expect(backupWarning({ configured: true, last_at: "2026-12-01T03:00:00Z" }, NOW)).toContain(
      "19 dias",
    );
    expect(backupWarning({ configured: true, last_at: null }, NOW)).toContain("Nenhum backup");
  });

  it("não avisa com cópia recente nem sem pasta configurada", () => {
    expect(backupWarning({ configured: true, last_at: "2026-12-15T03:00:00Z" }, NOW)).toBeNull();
    expect(backupWarning({ configured: false, last_at: null }, NOW)).toBeNull();
  });
});
