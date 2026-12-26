import { readFileSync } from "node:fs";
import vm from "node:vm";

import { afterEach, describe, expect, it } from "vitest";

import { destinations, dropHeldFile, heldFile, holdFile } from "./shared-file";

type Listener = (event: object) => void;
const ORIGIN = "https://carteira.example";

/** Roda o `sw.js` de verdade num navegador de mentira. */
function worker() {
  const listeners: Record<string, Listener> = {};
  vm.runInNewContext(readFileSync("public/sw.js", "utf8"), {
    URL,
    Response,
    self: {
      location: { origin: ORIGIN },
      addEventListener: (name: string, listener: Listener) => (listeners[name] = listener),
    },
  });
  const share = async (request: object) => {
    let answer: Promise<Response> | null = null;
    listeners.fetch({ request, respondWith: (r: Promise<Response>) => (answer = r) });
    return answer as Promise<Response> | null;
  };
  const ask = () => {
    let got: unknown = "nada";
    const port = { postMessage: (value: unknown) => (got = value) };
    listeners.message({ data: "shared-file", ports: [port] });
    return got;
  };
  return { share, ask };
}

const post = (file: unknown, path = "/receber/arquivo") => ({
  method: "POST",
  url: `${ORIGIN}${path}`,
  formData: async () => new Map([["arquivo", file]]),
});

describe("sw.js, arquivo compartilhado", () => {
  it("guarda o arquivo na memória, abre a tela e o entrega uma vez só", async () => {
    const { share, ask } = worker();
    const file = new File(["dados"], "extrato.ofx");
    const response = await share(post(file));
    expect(response?.status).toBe(303);
    expect(response?.headers.get("location")).toBe(`${ORIGIN}/receber`);
    expect(ask()).toBe(file);
    expect(ask()).toBeNull();
  });

  it("vazio, grande demais ou que não é arquivo fica de fora", async () => {
    const { share, ask } = worker();
    for (const bad of [new File([], "a.csv"), { size: 3 * 1024 * 1024 }, "texto", null]) {
      await share(post(bad));
      expect(ask()).toBeNull();
    }
  });

  it("não toca em nenhum outro pedido", async () => {
    const { share } = worker();
    expect(await share(post(null, "/api/imports"))).toBeNull();
    expect(await share({ method: "GET", url: `${ORIGIN}/receber/arquivo` })).toBeNull();
  });
});

describe("destino do arquivo", () => {
  afterEach(dropHeldFile);
  it("vem do tipo do arquivo", () => {
    expect(destinations("Extrato.OFX")).toEqual(["financas"]);
    expect(destinations("movimentacao.xlsx")).toEqual(["investimentos", "financas"]);
    expect(destinations("foto.png")).toEqual([]);
  });
  it("só a tela escolhida recebe", () => {
    const file = new File(["x"], "a.csv");
    holdFile("financas", file);
    expect(heldFile("investimentos")).toBeNull();
    expect(heldFile("financas")).toBe(file);
  });
});
