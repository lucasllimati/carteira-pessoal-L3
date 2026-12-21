import { describe, expect, it } from "vitest";

import {
  allocationNote,
  groupStatusText,
  otherGroupOf,
  parseGroupForm,
  percentLabel,
  trimPercent,
} from "./budget-groups";

describe("parseGroupForm", () => {
  it("aceita nome, porcentagem e categorias, sem repetir categoria", () => {
    expect(parseGroupForm("  Essenciais ", "50", ["a", "b", "a"])).toEqual({
      ok: true,
      input: { name: "Essenciais", percent: "50", category_ids: ["a", "b"] },
    });
  });

  it("entende a vírgula e as duas casas", () => {
    const result = parseGroupForm("Lazer", "12,5", []);
    expect(result).toEqual({
      ok: true,
      input: { name: "Lazer", percent: "12.5", category_ids: [] },
    });
  });

  it("junta os espaços do nome", () => {
    const result = parseGroupForm("Gastos   fixos", "30", []);
    expect(result.ok && result.input.name).toBe("Gastos fixos");
  });

  it("pede o nome", () => {
    expect(parseGroupForm("   ", "30", [])).toMatchObject({ ok: false, field: "name" });
  });

  it("recusa nome acima de 40 caracteres", () => {
    expect(parseGroupForm("A".repeat(41), "30", [])).toMatchObject({ ok: false, field: "name" });
    expect(parseGroupForm("A".repeat(40), "30", []).ok).toBe(true);
  });

  it.each(["", "abc", "0", "0,00", "-5", "100,01", "101", "12,345"])(
    "recusa a porcentagem %j",
    (percent) => {
      expect(parseGroupForm("Lazer", percent, [])).toMatchObject({ ok: false, field: "percent" });
    },
  );

  it("aceita 100", () => {
    expect(parseGroupForm("Tudo", "100", []).ok).toBe(true);
  });
});

describe("allocationNote", () => {
  it("diz quanto ainda dá para distribuir", () => {
    const note = allocationNote("80.00");
    expect(note.tone).toBe("ok");
    expect(note.text).toContain("20");
  });

  it("fecha em 100", () => {
    expect(allocationNote("100.00")).toEqual({
      tone: "ok",
      text: "Os grupos usam toda a receita do mês.",
    });
  });

  it("avisa quando passa de 100", () => {
    const note = allocationNote("110.00");
    expect(note.tone).toBe("warn");
    expect(note.text).toContain("passa de 100%");
  });
});

describe("groupStatusText", () => {
  it("sem receita no mês não compara", () => {
    expect(groupStatusText({ status: "none", remaining: null, target: null })).toEqual({
      label: "Sem receita neste mês ainda",
      verb: null,
      amount: null,
    });
  });

  it("com meta usa a situação do orçamento por categoria", () => {
    expect(groupStatusText({ status: "over", remaining: "-50.00", target: "100.00" })).toEqual({
      label: "Estourou",
      verb: "passou",
      amount: "50.00",
    });
    expect(groupStatusText({ status: "ok", remaining: "40.00", target: "100.00" })).toEqual({
      label: "Dentro",
      verb: "falta",
      amount: "40.00",
    });
  });
});

describe("otherGroupOf", () => {
  const groups = [
    { id: "g1", name: "Essenciais", category_ids: ["mercado", "aluguel"] },
    { id: "g2", name: "Lazer", category_ids: ["cinema"] },
  ];

  it("acha o outro grupo da categoria", () => {
    expect(otherGroupOf(groups, "cinema", "g1")).toBe("Lazer");
    expect(otherGroupOf(groups, "cinema", null)).toBe("Lazer");
  });

  it("não conta o grupo aberto", () => {
    expect(otherGroupOf(groups, "mercado", "g1")).toBeNull();
  });

  it("categoria solta não tem grupo", () => {
    expect(otherGroupOf(groups, "viagem", "g1")).toBeNull();
  });
});

describe("trimPercent e percentLabel", () => {
  it.each([
    ["50.00", "50"],
    ["100.00", "100"],
    ["100", "100"],
    ["15.50", "15,5"],
    ["0.50", "0,5"],
    ["12.25", "12,25"],
    ["10.00", "10"],
  ])("%j vira %j", (value, expected) => {
    expect(trimPercent(value)).toBe(expected);
    expect(percentLabel(value)).toBe(`${expected}%`);
  });
});
