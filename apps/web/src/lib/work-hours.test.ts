import { beforeEach, describe, expect, it, vi } from "vitest";

import { parseWorkHours, saveWorkHours, workHours, workTime } from "./work-hours";

const ANA = "ana@exemplo.com";

function memoryStorage() {
  const items = new Map<string, string>();
  return {
    getItem: (key: string) => items.get(key) ?? null,
    setItem: (key: string, value: string) => void items.set(key, value),
    removeItem: (key: string) => void items.delete(key),
    entries: () => [...items.entries()],
  };
}

describe("tempo de trabalho que paga um gasto", () => {
  // 5.190 por mês em 173 horas: 30 reais por hora.
  const time = (amount: string) => workTime(amount, "5190.00", 173);

  it("mostra minutos, horas com minutos e, acima de 10 horas, só as horas", () => {
    expect(time("15.00")).toBe("30 min");
    expect(time("30.00")).toBe("1 h");
    expect(time("45.00")).toBe("1 h 30 min");
    expect(time("299.99")).toBe("10 h");
    expect(time("800.00")).toBe("27 h");
    expect(time("60000.00")).toBe("2.000 h");
  });

  it("trata o valor pequeno demais, zerado e o estorno", () => {
    expect(time("0.10")).toBe("menos de 1 min");
    expect(time("0.00")).toBeNull();
    expect(time("-50.00")).toBeNull();
  });

  it("sem receita não há conta", () => {
    expect(workTime("50.00", "0.00", 173)).toBeNull();
  });
});

describe("horas por mês", () => {
  let local: ReturnType<typeof memoryStorage>;
  beforeEach(() => {
    local = memoryStorage();
    vi.stubGlobal("localStorage", local);
  });

  it("aceita só horas inteiras que cabem num mês", () => {
    expect(parseWorkHours(" 173 ")).toBe(173);
    expect(parseWorkHours("1")).toBe(1);
    expect(parseWorkHours("400")).toBe(400);
    for (const bad of ["", "0", "401", "8,5", "8.5", "-10", "1e2", "abc"]) {
      expect(parseWorkHours(bad)).toBeNull();
    }
  });

  it("começa desligado, vale por pessoa e desliga de novo", () => {
    expect(workHours(ANA)).toBeNull();
    saveWorkHours(ANA, 173);

    expect(workHours(ANA)).toBe(173);
    expect(workHours("bia@exemplo.com")).toBeNull();
    saveWorkHours(ANA, null);
    expect(workHours(ANA)).toBeNull();
  });

  it("guarda só as horas: nem e-mail nem renda", () => {
    saveWorkHours(ANA, 173);

    const [[key, value]] = local.entries();
    expect(value).toBe("173");
    expect(key).not.toContain("ana");
  });

  it("ignora o que não for válido no navegador e funciona com ele bloqueado", () => {
    saveWorkHours(ANA, 173);
    local.setItem(local.entries()[0][0], "9999");
    expect(workHours(ANA)).toBeNull();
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
    expect(workHours(ANA)).toBeNull();
    expect(() => saveWorkHours(ANA, 10)).not.toThrow();
  });
});
