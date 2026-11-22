import { afterEach, describe, expect, it, vi } from "vitest";

import {
  getActivePortfolio,
  loadActivePortfolio,
  PORTFOLIO_RESET_EVENT,
  setActivePortfolio,
} from "./active-portfolio";
import { ApiError, createTrade, me } from "./api";

const ID = "6f1c9a2e-0000-4000-8000-000000000002";
const OTHER = "6f1c9a2e-0000-4000-8000-000000000003";

function memoryStorage(): Storage {
  const data = new Map<string, string>();
  return {
    get length() {
      return data.size;
    },
    clear: () => data.clear(),
    getItem: (key) => data.get(key) ?? null,
    key: (index) => [...data.keys()][index] ?? null,
    removeItem: (key) => void data.delete(key),
    setItem: (key, value) => void data.set(key, value),
  };
}

function jsonResponse(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("carteira ativa", () => {
  it("lembra a carteira escolhida e volta para a principal com null", () => {
    vi.stubGlobal("localStorage", memoryStorage());

    setActivePortfolio(ID);
    expect(getActivePortfolio()).toBe(ID);

    setActivePortfolio(null);
    expect(getActivePortfolio()).toBeNull();
  });

  it("armazenamento bloqueado não quebra: a aba usa a escolha, só não é lembrada", () => {
    vi.stubGlobal("localStorage", {
      getItem: () => {
        throw new Error("bloqueado");
      },
      setItem: () => {
        throw new Error("bloqueado");
      },
      removeItem: () => {
        throw new Error("bloqueado");
      },
    });

    expect(() => setActivePortfolio(ID)).not.toThrow();
    expect(getActivePortfolio()).toBe(ID);
    expect(loadActivePortfolio()).toBeNull(); // uma aba nova começa pela principal
  });

  it("ignora valor guardado que não é um id", () => {
    const storage = memoryStorage();
    storage.setItem("carteira:active-portfolio", "<script>");
    vi.stubGlobal("localStorage", storage);

    expect(loadActivePortfolio()).toBeNull();
  });

  it("cada aba fica com a própria carteira: a escolha de outra aba não muda esta", () => {
    const storage = memoryStorage();
    vi.stubGlobal("localStorage", storage);
    setActivePortfolio(ID);

    // Outra aba troca de carteira: o localStorage muda, esta aba continua onde estava.
    storage.setItem("carteira:active-portfolio", OTHER);

    expect(getActivePortfolio()).toBe(ID);
    expect(loadActivePortfolio()).toBe(OTHER); // só uma aba nova (ou recarregada) parte dela
  });
});

describe("header da carteira ativa", () => {
  it("manda a carteira ativa em todo pedido", async () => {
    vi.stubGlobal("localStorage", memoryStorage());
    setActivePortfolio(ID);
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(200, { email: "a@b.com" }));
    vi.stubGlobal("fetch", fetchMock);

    await me();

    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(new Headers(init.headers).get("X-Carteira-Portfolio")).toBe(ID);
  });

  it("sem carteira ativa, não manda o header (vale a principal)", async () => {
    vi.stubGlobal("localStorage", memoryStorage());
    setActivePortfolio(null);
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(200, { email: "a@b.com" }));
    vi.stubGlobal("fetch", fetchMock);

    await me();

    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(new Headers(init.headers).has("X-Carteira-Portfolio")).toBe(false);
  });

  it("carteira que sumiu: volta para a principal, avisa e repete o pedido uma vez", async () => {
    vi.stubGlobal("localStorage", memoryStorage());
    const events: string[] = [];
    vi.stubGlobal("window", {
      dispatchEvent: (event: Event) => {
        events.push(event.type);
        return true;
      },
    });
    setActivePortfolio(ID);
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        jsonResponse(404, { detail: "Carteira não encontrada.", code: "portfolio_not_found" }),
      )
      .mockResolvedValueOnce(jsonResponse(200, { email: "a@b.com" }));
    vi.stubGlobal("fetch", fetchMock);

    await expect(me()).resolves.toEqual({ email: "a@b.com" });

    expect(fetchMock).toHaveBeenCalledTimes(2);
    const [, retried] = fetchMock.mock.calls[1] as [string, RequestInit];
    expect(new Headers(retried.headers).has("X-Carteira-Portfolio")).toBe(false);
    expect(getActivePortfolio()).toBeNull();
    expect(events).toEqual([PORTFOLIO_RESET_EVENT]);
  });

  it("numa gravação, não repete: a carteira sumiu e nada vai para a principal sem querer", async () => {
    vi.stubGlobal("localStorage", memoryStorage());
    vi.stubGlobal("window", { dispatchEvent: () => true });
    setActivePortfolio(ID);
    const fetchMock = vi
      .fn()
      .mockResolvedValue(
        jsonResponse(404, { detail: "Carteira não encontrada.", code: "portfolio_not_found" }),
      );
    vi.stubGlobal("fetch", fetchMock);

    const error = await createTrade({
      trade_date: "2026-01-10",
      ticker: "ITSA4",
      side: "buy",
      quantity: "1",
      unit_price: "10",
      fees: "0",
      currency: "BRL",
    }).catch((err: unknown) => err);

    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).message).toContain("principal");
    expect(getActivePortfolio()).toBeNull();
  });

  it("o 404 das rotas /portfolios (sem o código) não troca a carteira da aba", async () => {
    vi.stubGlobal("localStorage", memoryStorage());
    vi.stubGlobal("window", { dispatchEvent: () => true });
    setActivePortfolio(ID);
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(jsonResponse(404, { detail: "Carteira não encontrada." })),
    );

    const error = await me().catch((err: unknown) => err);

    expect(error).toBeInstanceOf(ApiError);
    expect(getActivePortfolio()).toBe(ID);
  });
});
