import { readFileSync } from "node:fs";
import vm from "node:vm";

import { describe, expect, it, vi } from "vitest";

import { fingerprint, keyBytes, support } from "./phone-notices";

const browser = (secure: boolean, userAgent: string, push: boolean) =>
  ({
    isSecureContext: secure,
    navigator: push ? { userAgent, serviceWorker: {} } : { userAgent },
    ...(push ? { PushManager: {}, Notification: {} } : {}),
  }) as unknown as Window & typeof globalThis;

describe("support", () => {
  it("diz o que falta para ligar", () => {
    expect(support(browser(true, "Android", true))).toBe("ok");
    expect(support(browser(false, "Android", true))).toBe("insecure");
    expect(support(browser(true, "iPhone", false))).toBe("install");
    expect(support(browser(true, "Android", false))).toBe("none");
  });
});

describe("chave e impressão", () => {
  it("lê base64url e calcula o SHA-256", async () => {
    expect([...keyBytes("-_8")]).toEqual([251, 255]);
    expect(await fingerprint("abc")).toBe(
      "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
    );
  });
});

type Handler = (event: { waitUntil: (work: Promise<unknown>) => void }) => void;

/** Roda o `sw.js` de verdade num navegador de mentira. */
function worker(answer: () => Promise<unknown>) {
  const handlers: Record<string, Handler> = {};
  const showNotification = vi.fn();
  const openWindow = vi.fn();
  vm.runInNewContext(readFileSync("public/sw.js", "utf8"), {
    URL,
    AbortSignal,
    fetch: answer,
    self: {
      location: { origin: "https://carteira.example" },
      registration: { showNotification },
      clients: { matchAll: async () => [], openWindow },
      addEventListener: (name: string, handler: Handler) => (handlers[name] = handler),
    },
  });
  const fire = async (name: string, event: object = {}) => {
    let work: Promise<unknown> = Promise.resolve();
    handlers[name]({ ...event, waitUntil: (w: Promise<unknown>) => (work = w) });
    await work;
  };
  return { fire, showNotification, openWindow, handlers };
}

describe("sw.js", () => {
  it("mostra o texto que a Carteira responde", async () => {
    const items = [
      { title: "Fatura Nubank vence hoje", url: "/financas" },
      { title: "DARF de 11/2026 vence hoje", url: "/imposto" },
    ];
    const one = worker(async () => ({ ok: true, json: async () => items.slice(0, 1) }));
    await one.fire("push");
    expect(one.showNotification.mock.calls[0][1]).toMatchObject({
      body: "Fatura Nubank vence hoje",
      data: { url: "/financas" },
    });
    const two = worker(async () => ({ ok: true, json: async () => items }));
    await two.fire("push");
    expect(two.showNotification.mock.calls[0][1].body).toBe("Fatura Nubank vence hoje (e mais 1)");
  });

  it("sem sessão ou sem servidor, avisa sem dizer o que é", async () => {
    for (const answer of [async () => ({ ok: false }), () => Promise.reject(new Error("rede"))]) {
      const { fire, showNotification } = worker(answer);
      await fire("push");
      expect(showNotification.mock.calls[0][1].body).toBe("Há algo para olhar na Carteira");
    }
  });

  it("o toque nunca leva para fora da Carteira, e nada fica guardado", async () => {
    const { fire, openWindow, handlers } = worker(async () => ({ ok: false }));
    const click = (url: string) =>
      fire("notificationclick", { notification: { close: () => {}, data: { url } } });
    await click("/imposto");
    await click("//evil.example/x");
    expect(openWindow.mock.calls.flat()).toEqual([
      "https://carteira.example/imposto",
      "https://carteira.example",
    ]);
    // Os pedidos das telas passam direto; o único caso tratado está em shared-file.test.ts.
    expect(readFileSync("public/sw.js", "utf8")).not.toMatch(/caches|indexedDB/);
    expect(Object.keys(handlers)).toContain("fetch");
  });
});
