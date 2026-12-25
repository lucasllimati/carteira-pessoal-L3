import { describe, expect, it } from "vitest";

import { deviceName, lastUse, revokedMessage, signedInAt } from "./devices";

describe("aparelhos conectados", () => {
  it("usa o nome da API ou diz que não identificou", () => {
    expect(deviceName({ device: "Chrome no Windows" })).toBe("Chrome no Windows");
    expect(deviceName({ device: null })).toBe("Aparelho não identificado");
  });

  it("o atual está em uso; os outros mostram data e hora", () => {
    const at = "2026-12-23T15:30:00Z";
    expect(lastUse({ current: true, last_seen_at: at })).toBe("Em uso agora");
    expect(lastUse({ current: false, last_seen_at: at })).toMatch(
      /^Último uso: 23\/12\/2026,? \d\d:30$/,
    );
    expect(signedInAt({ created_at: at })).toMatch(/^entrou em 23\/12\/2026,? \d\d:30$/);
  });

  it("conta no singular e no plural", () => {
    expect(revokedMessage(0)).toBe("Nenhum outro aparelho estava conectado.");
    expect(revokedMessage(1)).toBe("1 aparelho desconectado.");
    expect(revokedMessage(3)).toBe("3 aparelhos desconectados.");
  });
});
