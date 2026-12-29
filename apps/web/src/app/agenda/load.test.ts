import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import * as api from "@/lib/api";

import { loadAgenda } from "./load";

vi.mock("@/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api")>()),
  listFinanceAccounts: vi.fn(),
  getIncome: vi.fn(),
  getForecastProjection: vi.fn(),
  listHoldings: vi.fn(),
  getLending: vi.fn(),
  getRecurringDue: vi.fn(),
  getReceivables: vi.fn(),
  getPayables: vi.fn(),
  getYearDates: vi.fn(),
}));

const account = (id: string, currency: "BRL" | "USD") =>
  ({ id, name: id, kind: "checking", currency, archived: false }) as api.FinanceAccount;

const occurrence = (
  recurring_id: string,
  date: string,
  amount: string,
  state: api.OccurrenceState = "open",
  account_id = "a1",
): api.RecurringOccurrence => ({
  recurring_id,
  description: `Modelo ${recurring_id}`,
  account_id,
  category_id: null,
  amount,
  date,
  state,
  transaction_id: null,
  suggested_amount: null,
  suggested_count: 0,
  missing: false,
});

describe("loadAgenda: recorrentes", () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date(2026, 11, 15));
    vi.mocked(api.listFinanceAccounts).mockResolvedValue([
      account("a1", "BRL"),
      account("a2", "USD"),
    ]);
    vi.mocked(api.getIncome).mockResolvedValue({ events: [], announced: [] } as never);
    vi.mocked(api.getForecastProjection).mockResolvedValue({ occurrences: [] } as never);
    vi.mocked(api.listHoldings).mockResolvedValue([]);
    vi.mocked(api.getPayables).mockResolvedValue({ open: [], paid: [] });
    vi.mocked(api.getReceivables).mockResolvedValue({
      credits: [],
      open: [],
      received: [],
      given_up: [],
    });
    vi.mocked(api.getYearDates).mockResolvedValue(null as never);
    vi.mocked(api.getLending).mockResolvedValue({ open: [] } as never);
    vi.mocked(api.getRecurringDue).mockImplementation(async (month) =>
      month === "2026-12"
        ? [
            occurrence("r1", "2026-12-20", "-1500.00"),
            occurrence("r2", "2026-12-10", "-80.00", "posted"),
            occurrence("r3", "2026-12-12", "-30.00", "skipped"),
            occurrence("r4", "2026-12-14", "-60.00", "arrived"),
          ]
        : [occurrence("r5", "2027-01-05", "-12.00", "open", "a2")],
    );
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.clearAllMocks();
  });

  it("traz só as ocorrências em aberto, na moeda da conta, de cada mês", async () => {
    const data = await loadAgenda([0, 1]);

    expect(data.recurring).toEqual([
      {
        id: "r1",
        description: "Modelo r1",
        date: "2026-12-20",
        amount: "-1500.00",
        currency: "BRL",
      },
      { id: "r5", description: "Modelo r5", date: "2027-01-05", amount: "-12.00", currency: "USD" },
    ]);
    expect(data.failed).toEqual([]);
  });

  it("lê um mês de cada vez e só os que a janela alcança", async () => {
    let running = 0;
    let peak = 0;
    const months: string[] = [];
    vi.mocked(api.getRecurringDue).mockImplementation(async (month) => {
      running += 1;
      peak = Math.max(peak, running);
      months.push(month);
      await Promise.resolve();
      await Promise.resolve();
      running -= 1;
      return [];
    });

    // 15/12 + 60 dias = 13/02: março só começa depois, então não é lido.
    await loadAgenda([0, 1, 2, 3]);

    expect(months).toEqual(["2026-12", "2027-01", "2027-02"]);
    expect(peak).toBe(1);
  });

  it("nos próximos 7 dias, só o mês que eles alcançam", async () => {
    await loadAgenda([0, 1], 7);

    expect(vi.mocked(api.getRecurringDue).mock.calls).toEqual([["2026-12"]]);
  });

  it("uma ocorrência de conta que a lista não trouxe fica de fora, sem moeda chutada", async () => {
    vi.mocked(api.getRecurringDue).mockResolvedValue([
      occurrence("r1", "2026-12-20", "-5.00", "open", "conta-nova"),
    ]);

    expect((await loadAgenda([0])).recurring).toEqual([]);
  });

  it("não espera a previsão: ela pode demorar e os recorrentes chegam", async () => {
    let release = () => {};
    const held = new Promise<void>((resolve) => {
      release = resolve;
    });
    vi.mocked(api.getForecastProjection).mockImplementation(async () => {
      await held;
      return { occurrences: [] } as never;
    });
    vi.mocked(api.getRecurringDue).mockImplementation(async (month) => {
      // Só depois de ler o último mês a previsão é liberada: esperar por ela travaria.
      if (month === "2027-01") release();
      return [occurrence(`r-${month}`, `${month}-20`, "-1.00")];
    });

    const data = await loadAgenda([0, 1]);

    expect(data.recurring?.map((r) => r.id)).toEqual(["r-2026-12", "r-2027-01"]);
  });

  it('a previsão que um recorrente cobre (ou que já foi realizada) não vira "sem dia certo"', async () => {
    const forecast = (id: string, realized: string | null, covered_by: string | null) => ({
      forecast_id: id,
      name: `Previsão ${id}`,
      category_id: "c1",
      amount: "100.00",
      realized,
      covered_by,
    });
    vi.mocked(api.getForecastProjection).mockResolvedValue({
      occurrences: [
        forecast("aberta", null, null),
        forecast("realizada", "98.00", null),
        forecast("coberta", null, "Aluguel"),
      ],
    } as never);

    const data = await loadAgenda([0]);

    expect(data.planned.map((o) => o.forecast_id)).toEqual(["aberta"]);
  });

  it("se a previsão falha, os recorrentes continuam", async () => {
    vi.mocked(api.getForecastProjection).mockRejectedValue(new Error("fora do ar"));

    const data = await loadAgenda([0]);

    expect(data.failed).toEqual(["gastos previstos"]);
    expect(data.recurring).toHaveLength(1);
  });

  it("se os recorrentes falham, avisa e mantém o resto", async () => {
    vi.mocked(api.getRecurringDue).mockRejectedValue(new Error("fora do ar"));
    vi.mocked(api.listHoldings).mockResolvedValue([{ id: "h1" }] as never);

    const data = await loadAgenda([0]);

    expect(data.recurring).toEqual([]);
    expect(data.failed).toEqual(["recorrentes"]);
    expect(data.holdings).toHaveLength(1);
  });

  it("sem sessão, a tela inteira trata", async () => {
    vi.mocked(api.getRecurringDue).mockRejectedValue(new api.UnauthorizedError("Sessão expirada"));

    await expect(loadAgenda([0])).rejects.toBeInstanceOf(api.UnauthorizedError);
  });
});
