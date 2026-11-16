import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError, getPortfolio, importFile, login, me, UnauthorizedError } from "./api";

function mockFetch(status: number, body: unknown) {
  // Uma resposta nova por chamada: o corpo de um Response só pode ser lido uma vez.
  const fetchMock = vi.fn().mockImplementation(
    async () =>
      new Response(body === undefined ? null : JSON.stringify(body), {
        status,
        headers: { "content-type": "application/json" },
      }),
  );
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("cliente da API", () => {
  it("envia o header anti-CSRF e JSON no login", async () => {
    const fetchMock = mockFetch(200, { email: "ana@example.com" });

    await expect(login("ana@example.com", "senha longa demais")).resolves.toEqual({
      email: "ana@example.com",
    });

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/auth/login");
    expect(init.method).toBe("POST");
    expect(new Headers(init.headers).get("X-Carteira-Client")).toBe("web");
    expect(JSON.parse(init.body as string)).toEqual({
      email: "ana@example.com",
      password: "senha longa demais",
    });
  });

  it("transforma 401 em UnauthorizedError", async () => {
    mockFetch(401, { detail: "Faça login para continuar." });

    await expect(me()).rejects.toBeInstanceOf(UnauthorizedError);
  });

  it("usa a mensagem da API nos outros erros", async () => {
    mockFetch(422, { detail: "Nenhum lançamento válido no arquivo." });

    await expect(importFile(new File(["x"], "c.csv"))).rejects.toThrow(
      "Nenhum lançamento válido no arquivo.",
    );
  });

  it("explica quando a API está fora do ar", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));

    const error = await getPortfolio(false).catch((e: unknown) => e);

    expect(error).toBeInstanceOf(ApiError);
    expect((error as Error).message).toMatch(/API/);
  });

  it("pede cotações só com opt-in", async () => {
    const fetchMock = mockFetch(200, { positions: [] });

    await getPortfolio(true);
    await getPortfolio(false);

    expect(fetchMock.mock.calls.map((call) => call[0])).toEqual([
      "/api/portfolio?quotes=true",
      "/api/portfolio",
    ]);
  });
});
