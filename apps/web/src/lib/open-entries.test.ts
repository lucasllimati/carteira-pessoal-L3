import { describe, expect, it, vi } from "vitest";

import { askEntries, onEntriesAsked } from "./open-entries";

describe("abrir um lançamento pela busca", () => {
  it("guarda o pedido até Finanças abrir, uma vez só, e entrega os próximos na hora", () => {
    askEntries({ month: "2026-11", search: "um" });
    const first = vi.fn();
    const stop = onEntriesAsked(first);
    expect(first).toHaveBeenCalledWith({ month: "2026-11", search: "um" });
    askEntries({ month: "2026-10", search: "dois" });
    expect(first).toHaveBeenCalledTimes(2);
    stop();
    const second = vi.fn();
    onEntriesAsked(second)();
    expect(second).not.toHaveBeenCalled();
  });
});
