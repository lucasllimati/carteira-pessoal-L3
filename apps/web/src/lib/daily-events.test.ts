import { beforeEach, describe, expect, it, vi } from "vitest";

import type { EventSearch } from "./api";
import { dailyEvents, eventReminders, forgetDailyEvents, searchEvents } from "./daily-events";

const search = vi.hoisted(() => vi.fn());
vi.mock("./api", () => ({ searchCorporateEvents: search }));

const empty: EventSearch = {
  items: [],
  failed: [],
  skipped: [],
  official: true,
  costs: [],
  offers: [],
};

beforeEach(() => {
  forgetDailyEvents();
  search.mockReset();
  search.mockResolvedValue(empty);
});

describe("busca diária de eventos", () => {
  it("uma por dia e por pessoa; depois de mudar um evento, pergunta de novo", async () => {
    await dailyEvents("ana@example.com");
    await dailyEvents("ana@example.com");
    expect(search).toHaveBeenCalledTimes(1);
    await dailyEvents("bia@example.com");
    expect(search).toHaveBeenCalledTimes(2);
    forgetDailyEvents();
    await dailyEvents("bia@example.com");
    expect(search).toHaveBeenCalledTimes(3);
  });

  it("duas telas ao mesmo tempo dividem a mesma busca, e a que falha não fica guardada", async () => {
    await Promise.all([searchEvents("ana@example.com"), searchEvents("ana@example.com")]);
    expect(search).toHaveBeenCalledTimes(1);
    search.mockRejectedValueOnce(new Error("fora do ar"));
    await expect(searchEvents("ana@example.com")).rejects.toThrow("fora do ar");
    await dailyEvents("ana@example.com");
    expect(search).toHaveBeenCalledTimes(3);
  });

  it("com a B3 fora do ar, a resposta incompleta não vale pelo dia todo", async () => {
    search.mockResolvedValueOnce({ ...empty, failed: ["ITSA4"], official: false });
    await dailyEvents("ana@example.com");
    await dailyEvents("ana@example.com");
    await dailyEvents("ana@example.com");
    expect(search).toHaveBeenCalledTimes(2);
  });

  it("o lembrete só conta o que dá para confirmar", () => {
    const cost = {
      event_id: "e1",
      event_date: "2025-05-02",
      ticker: "ITSA4",
      kind: "bonus" as const,
      quantity: "1",
      unit_cost: null,
      notice_url: "https://www.rad.cvm.gov.br/x",
    };
    expect(eventReminders({ ...empty, costs: [cost] })).toEqual([]);
    const [first] = eventReminders({ ...empty, costs: [{ ...cost, unit_cost: "5" }] });
    expect(first.text).toBe("1 evento da B3 para confirmar");
  });
});
