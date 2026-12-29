import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  clearIdleNotice,
  hideOnOpen,
  idleMinutes,
  idleNoticePending,
  isIdle,
  markIdleSignOut,
  quotesOn,
  saveHideOnOpen,
  saveIdleMinutes,
  saveQuotesOn,
  sharedActivity,
  writeSharedActivity,
} from "./privacy-prefs";

const ANA = "ana@exemplo.com";
const BIA = "bia@exemplo.com";

function memoryStorage() {
  const items = new Map<string, string>();
  return {
    getItem: (key: string) => items.get(key) ?? null,
    setItem: (key: string, value: string) => void items.set(key, value),
    removeItem: (key: string) => void items.delete(key),
    keys: () => [...items.keys()],
  };
}

describe("preferências de privacidade", () => {
  let local: ReturnType<typeof memoryStorage>;

  beforeEach(() => {
    local = memoryStorage();
    vi.stubGlobal("localStorage", local);
    vi.stubGlobal("sessionStorage", memoryStorage());
  });

  it("começa desligado: abre com os valores à mostra e nunca sai sozinho", () => {
    expect(hideOnOpen(ANA)).toBe(false);
    expect(idleMinutes(ANA)).toBe(0);
  });

  it("lembra a escolha de cada pessoa e uma não muda a outra", () => {
    saveHideOnOpen(ANA, true);
    saveIdleMinutes(ANA, 15);

    expect(hideOnOpen(ANA)).toBe(true);
    expect(idleMinutes(ANA)).toBe(15);
    expect(hideOnOpen(BIA)).toBe(false);
    expect(idleMinutes(BIA)).toBe(0);
    saveHideOnOpen(ANA, false);
    expect(hideOnOpen(ANA)).toBe(false);
  });

  it("as cotações ligadas voltam só para quem ligou", () => {
    expect(quotesOn(ANA)).toBe(false);
    saveQuotesOn(ANA, true);
    expect(quotesOn(ANA)).toBe(true);
    expect(quotesOn(BIA)).toBe(false);
    saveQuotesOn(ANA, false);
    expect(quotesOn(ANA)).toBe(false);
  });

  it("não guarda o e-mail: a chave leva só o resumo", () => {
    saveHideOnOpen(ANA, true);
    saveIdleMinutes(ANA, 30);

    expect(local.keys().some((key) => key.includes("ana"))).toBe(false);
  });

  it("valor salvo fora da lista vira nunca", () => {
    for (const bad of ["7", "-5", "abc", "", "1e3", "0.5"]) {
      local.setItem(`carteira:idle-minutes:${tagOf(ANA)}`, bad);
      expect(idleMinutes(ANA)).toBe(0);
    }
  });

  it("com o armazenamento bloqueado nada quebra", () => {
    const blocked = {
      getItem: () => {
        throw new Error("blocked");
      },
      setItem: () => {
        throw new Error("blocked");
      },
      removeItem: () => {
        throw new Error("blocked");
      },
    };
    vi.stubGlobal("localStorage", blocked);
    vi.stubGlobal("sessionStorage", blocked);

    expect(() => saveIdleMinutes(ANA, 5)).not.toThrow();
    expect(idleMinutes(ANA)).toBe(0);
    expect(hideOnOpen(ANA)).toBe(false);
    expect(sharedActivity()).toBe(0);
    expect(idleNoticePending()).toBe(false);
  });

  it("o aviso de saída por inatividade vale até ser limpo", () => {
    expect(idleNoticePending()).toBe(false);
    markIdleSignOut();
    expect(idleNoticePending()).toBe(true);
    expect(idleNoticePending()).toBe(true);
    clearIdleNotice();
    expect(idleNoticePending()).toBe(false);
  });

  it("guarda o último uso para as outras abas e ignora lixo", () => {
    expect(sharedActivity()).toBe(0);
    writeSharedActivity(1_700_000_000_000);
    expect(sharedActivity()).toBe(1_700_000_000_000);
    local.setItem("carteira:last-activity", "não é número");
    expect(sharedActivity()).toBe(0);
  });
});

describe("isIdle", () => {
  const MINUTE = 60_000;

  it("só conta a partir do tempo escolhido", () => {
    expect(isIdle(0, 14 * MINUTE + 59_999, 15)).toBe(false);
    expect(isIdle(0, 15 * MINUTE, 15)).toBe(true);
    expect(isIdle(0, 16 * MINUTE, 15)).toBe(true);
  });

  it("zero desliga, por mais que passe", () => {
    expect(isIdle(0, 24 * 60 * MINUTE, 0)).toBe(false);
  });

  it("relógio que voltou no tempo não derruba a sessão", () => {
    expect(isIdle(10 * MINUTE, 0, 5)).toBe(false);
  });
});

/** A mesma chave que `ownerTag` monta, sem importar a função só para o teste. */
function tagOf(email: string): string {
  let hash = 5381;
  for (const char of email.toLowerCase()) hash = ((hash * 33) ^ char.charCodeAt(0)) >>> 0;
  return hash.toString(36);
}
