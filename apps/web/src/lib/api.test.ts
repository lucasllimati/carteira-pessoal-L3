import { afterEach, describe, expect, it, vi } from "vitest";

import {
  checkHealth,
  confirmIssue,
  deleteAccount,
  exportData,
  getPortfolio,
  importFile,
  login,
  me,
  revokeOtherSessions,
  ServiceUnavailableError,
  UnauthorizedError,
  getMonthlyTax,
  getReturns,
  invalidateMonthlyTax,
} from "./api";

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

  it("confirma um aviso mandando JSON (sem o Content-Type a API recusa com 422)", async () => {
    const fetchMock = mockFetch(204, undefined);

    await confirmIssue({
      kind: "value_outlier",
      ticker: "AESB3",
      trade_id: "11111111-1111-1111-1111-111111111111",
      fingerprint: "value_outlier|AESB3|2024-09-13|11.6||||692|",
    } as Parameters<typeof confirmIssue>[0]);

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/portfolio/issues/confirm");
    expect(new Headers(init.headers).get("Content-Type")).toBe("application/json");
    expect(JSON.parse(init.body as string)).toEqual({
      kind: "value_outlier",
      ref_id: "11111111-1111-1111-1111-111111111111",
      fingerprint: "value_outlier|AESB3|2024-09-13|11.6||||692|",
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

  it("só pede as linhas excluídas de volta quando a pessoa escolhe", async () => {
    const fetchMock = mockFetch(201, { excluded: 0 });
    const file = new File(["x"], "c.csv");

    await importFile(file);
    await importFile(file, true);

    const sent = fetchMock.mock.calls.map(([, init]) =>
      ((init as RequestInit).body as FormData).get("restore_excluded"),
    );
    expect(sent).toEqual([null, "true"]);
  });

  it("só manda a data de corte quando a pessoa escolhe uma", async () => {
    const fetchMock = mockFetch(201, { excluded: 0 });
    const file = new File(["x"], "c.csv");

    await importFile(file);
    await importFile(file, false, "2026-01-01");

    const sent = fetchMock.mock.calls.map(([, init]) =>
      ((init as RequestInit).body as FormData).get("since"),
    );
    expect(sent).toEqual([null, "2026-01-01"]);
  });

  it("validação de formato da API vira mensagem em português, não 'erro 422'", async () => {
    mockFetch(422, { detail: [{ type: "too_long", msg: "List should have at most 8 items" }] });

    await expect(importFile(new File(["x"], "c.csv"))).rejects.toThrow(
      "Algum campo veio fora do formato aceito. Confira e tente de novo.",
    );
  });

  it("rede indisponível vira ServiceUnavailableError", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));

    const error = await getPortfolio(false).catch((e: unknown) => e);

    expect(error).toBeInstanceOf(ServiceUnavailableError);
    expect((error as Error).message).toMatch(/indisponível/);
  });

  it.each([500, 502, 503, 504])(
    "%i sem resposta da API vira ServiceUnavailableError",
    async (status) => {
      vi.stubGlobal(
        "fetch",
        vi.fn().mockImplementation(async () => new Response("Internal Server Error", { status })),
      );

      await expect(me()).rejects.toBeInstanceOf(ServiceUnavailableError);
    },
  );

  it("erro 5xx com mensagem da API continua sendo erro comum", async () => {
    mockFetch(500, { detail: "Valores fora do intervalo aceito." });

    const error = await me().catch((e: unknown) => e);

    expect(error).not.toBeInstanceOf(ServiceUnavailableError);
    expect((error as Error).message).toBe("Valores fora do intervalo aceito.");
  });

  it("checkHealth diz se a API respondeu", async () => {
    mockFetch(200, { status: "ok" });
    await expect(checkHealth()).resolves.toBe(true);

    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    await expect(checkHealth()).resolves.toBe(false);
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

  it("baixa a exportação como arquivo, com o nome dado pela API", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response('{"format":"carteira-export"}', {
        status: 200,
        headers: {
          "content-type": "application/json",
          "content-disposition": 'attachment; filename="carteira-export-2026-11-16.json"',
        },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    const result = await exportData("minha senha");

    expect(result.fileName).toBe("carteira-export-2026-11-16.json");
    expect(await result.blob.text()).toBe('{"format":"carteira-export"}');
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/account/export");
    expect(init.method).toBe("POST");
    expect(JSON.parse(String(init.body))).toEqual({ password: "minha senha" });
    expect(new Headers(init.headers).get("X-Carteira-Client")).toBe("web");
    expect(new Headers(init.headers).get("Content-Type")).toBe("application/json");
  });

  it("manda o código do 2FA na exportação quando há um", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValue(
        new Response("{}", { status: 200, headers: { "content-type": "application/json" } }),
      );
    vi.stubGlobal("fetch", fetchMock);

    await exportData("minha senha", "123456");

    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(JSON.parse(String(init.body))).toEqual({ password: "minha senha", code: "123456" });
  });

  it("não baixa nada quando a senha está errada", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ detail: "Senha incorreta." }), {
          status: 403,
          headers: { "content-type": "application/json" },
        }),
      ),
    );

    await expect(exportData("errada")).rejects.toThrow("Senha incorreta.");
  });

  it("encerra as outras sessões e devolve quantas caíram", async () => {
    const fetchMock = mockFetch(200, { revoked: 2 });

    await expect(revokeOtherSessions("minha senha")).resolves.toBe(2);

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/account/sessions/revoke-others");
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body as string)).toEqual({ password: "minha senha" });
  });

  it("com a verificação em duas etapas, envia também o código", async () => {
    const fetchMock = mockFetch(200, { revoked: 1 });

    await revokeOtherSessions("minha senha", "123456");
    await deleteAccount("minha senha", "APAGAR", "ABCDE-12345");

    const bodies = fetchMock.mock.calls.map(([, init]) =>
      JSON.parse((init as RequestInit).body as string),
    );
    expect(bodies[0]).toEqual({ password: "minha senha", code: "123456" });
    expect(bodies[1]).toEqual({
      password: "minha senha",
      confirmation: "APAGAR",
      code: "ABCDE-12345",
    });
  });

  it("guarda o identificador estável do erro (ex.: desafio vencido)", async () => {
    mockFetch(401, { detail: "Entre com a senha de novo.", code: "challenge_expired" });

    const error = await me().catch((err: unknown) => err);

    expect(error).toBeInstanceOf(UnauthorizedError);
    expect((error as UnauthorizedError).code).toBe("challenge_expired");
    expect((error as UnauthorizedError).message).toBe("Entre com a senha de novo.");
  });

  it("apaga a conta enviando senha e confirmação", async () => {
    const fetchMock = mockFetch(204, undefined);

    await deleteAccount("minha senha", "APAGAR");

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/account/delete");
    expect(JSON.parse(init.body as string)).toEqual({
      password: "minha senha",
      confirmation: "APAGAR",
    });
  });

  it("mostra a mensagem da API quando a senha está errada", async () => {
    mockFetch(403, { detail: "Senha incorreta." });

    await expect(deleteAccount("errada", "APAGAR")).rejects.toThrow("Senha incorreta.");
  });
});

describe("imposto mensal compartilhado", () => {
  it("duas chamadas ao mesmo tempo viram um pedido só (a API aceita um relatório por vez)", async () => {
    const fetchMock = mockFetch(200, { months: [] });

    const [first, second] = await Promise.all([getMonthlyTax(), getMonthlyTax()]);

    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(first).toEqual(second);
    await getMonthlyTax();
    expect(fetchMock).toHaveBeenCalledTimes(2); // depois de terminar, um pedido novo
  });
});

describe("imposto mensal depois de marcar um DARF como pago", () => {
  it("um pedido começado antes da gravação não é reaproveitado depois dela", async () => {
    let release: () => void = () => {};
    const fetchMock = vi
      .fn()
      .mockImplementationOnce(
        () =>
          new Promise<Response>((resolve) => {
            release = () =>
              resolve(new Response(JSON.stringify({ months: [], stale: true }), { status: 200 }));
          }),
      )
      .mockImplementation(
        async () => new Response(JSON.stringify({ months: [], stale: false }), { status: 200 }),
      );
    vi.stubGlobal("fetch", fetchMock);

    const before = getMonthlyTax();
    invalidateMonthlyTax(); // gravou um pagamento enquanto o pedido estava aberto
    const after = getMonthlyTax();
    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
    expect(fetchMock).toHaveBeenCalledTimes(1); // o novo espera o anterior terminar
    release();

    await expect(before).resolves.toMatchObject({ stale: true });
    await expect(after).resolves.toMatchObject({ stale: false });
    expect(fetchMock).toHaveBeenCalledTimes(2); // um depois do outro, nunca ao mesmo tempo
  });

  it("pede a carteira inteira em reais só na moeda real", async () => {
    const fetchMock = mockFetch(200, {});

    await getReturns("BRL", true, null, true);
    await getReturns("USD", true, null, true);

    const urls = fetchMock.mock.calls.map((call) => call[0] as string);
    expect(urls[0]).toBe("/api/portfolio/returns?currency=BRL&quotes=true&combined=true");
    expect(urls[1]).toBe("/api/portfolio/returns?currency=USD&quotes=true");
  });
});

describe("leituras iguais ao mesmo tempo", () => {
  it("dividem um pedido só; depois de terminar, a próxima busca de novo", async () => {
    const fetchMock = mockFetch(200, { positions: [] });
    await Promise.all([getPortfolio(false), getPortfolio(false), getPortfolio(true)]);
    expect(fetchMock).toHaveBeenCalledTimes(2);

    await getPortfolio(false);
    expect(fetchMock).toHaveBeenCalledTimes(3);
  });

  it("uma gravação no meio impede de reaproveitar a leitura de antes dela", async () => {
    const fetchMock = mockFetch(200, { positions: [] });
    const before = getPortfolio(false);
    const saving = login("ana@example.com", "segredo");
    const after = getPortfolio(false);
    await Promise.all([before, saving, after]);
    expect(fetchMock).toHaveBeenCalledTimes(3);
  });

  it("o erro chega a todos e não fica guardado", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    const both = await Promise.allSettled([getPortfolio(false), getPortfolio(false)]);
    expect(both.map((r) => r.status)).toEqual(["rejected", "rejected"]);

    mockFetch(200, { positions: [] });
    await expect(getPortfolio(false)).resolves.toEqual({ positions: [] });
  });
});
