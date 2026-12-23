import { afterEach, describe, expect, it, vi } from "vitest";

import {
  isSnoozed,
  needsSecurityNotice,
  readSnooze,
  saveSnooze,
  SECURITY_NOTICE_SNOOZE_DAYS,
  snoozeKey,
} from "./security-notice";

describe("needsSecurityNotice", () => {
  it("avisa quando a verificação em duas etapas está desligada", () => {
    expect(needsSecurityNotice({ twoFactor: false })).toBe(true);
  });

  it("não avisa com a verificação em duas etapas ligada", () => {
    expect(needsSecurityNotice({ twoFactor: true })).toBe(false);
  });
});

describe("isSnoozed", () => {
  const now = new Date("2026-12-23T12:00:00Z");
  const daysAgo = (days: number) => new Date(now.getTime() - days * 86_400_000).toISOString();

  it("sem registro, não está adiado", () => {
    expect(isSnoozed(null, now)).toBe(false);
  });

  it("esconde por 7 dias e volta depois", () => {
    expect(SECURITY_NOTICE_SNOOZE_DAYS).toBe(7);
    expect(isSnoozed(daysAgo(0), now)).toBe(true);
    expect(isSnoozed(daysAgo(6.9), now)).toBe(true);
    expect(isSnoozed(daysAgo(7), now)).toBe(false);
    expect(isSnoozed(daysAgo(30), now)).toBe(false);
  });

  it("valor ilegível ou data no futuro não esconde a faixa", () => {
    expect(isSnoozed("não é data", now)).toBe(false);
    expect(isSnoozed(daysAgo(-3), now)).toBe(false);
  });
});

describe("preferência neste navegador", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  function stubStorage() {
    const data = new Map<string, string>();
    vi.stubGlobal("localStorage", {
      getItem: (key: string) => data.get(key) ?? null,
      setItem: (key: string, value: string) => void data.set(key, value),
    });
    return data;
  }

  it("guarda só a data do clique, numa chave de cada pessoa", () => {
    const data = stubStorage();
    const moment = new Date("2026-12-23T12:00:00Z");

    saveSnooze("ana@example.com", moment);

    expect([...data.entries()]).toEqual([[snoozeKey("ana@example.com"), moment.toISOString()]]);
    expect(readSnooze("ana@example.com")).toBe(moment.toISOString());
    // No mesmo navegador, outra pessoa não herda o "agora não".
    expect(readSnooze("bia@example.com")).toBeNull();
    expect(snoozeKey("ana@example.com")).not.toBe(snoozeKey("bia@example.com"));
    expect(snoozeKey("ana@example.com")).not.toContain("ana");
  });

  it("com o armazenamento bloqueado, não quebra e só não lembra", () => {
    vi.stubGlobal("localStorage", {
      getItem: () => {
        throw new Error("bloqueado");
      },
      setItem: () => {
        throw new Error("bloqueado");
      },
    });

    expect(() => saveSnooze("ana@example.com", new Date())).not.toThrow();
    expect(readSnooze("ana@example.com")).toBeNull();
  });
});
