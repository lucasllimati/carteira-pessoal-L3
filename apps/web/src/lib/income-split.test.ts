import { describe, expect, it } from "vitest";

import type { IncomeSplit } from "./income-filters";
import { monthParts, rowsByMonth, splitParts } from "./income-split";

const row = (month: string, key: string, amount: string, currency: "BRL" | "USD" = "BRL") => ({
  month,
  key,
  amount,
  currency,
});
const name = (key: string) => key || "Sem setor";
const parts = (
  rows: ReturnType<typeof row>[],
  split: IncomeSplit,
  available_sectors: string[] = [],
  codes: string[] = [],
) =>
  splitParts(
    {
      month_split: rows,
      available_sectors,
      available_codes: codes.map((code) => ({ code, main: code })),
    },
    split,
    "BRL",
    name,
  );

describe("splitParts", () => {
  it("classe tem a cor fixa dela, na ordem da paleta, e só a moeda escolhida entra", () => {
    const found = parts(
      [
        row("2026-01", "fiis", "90.00"),
        row("2026-01", "acoes", "10.00"),
        row("2026-01", "stocks", "5.00", "USD"),
      ],
      "class",
    );

    expect(found).toEqual([
      { keys: ["acoes"], label: "acoes", colorClass: "bg-[var(--cat-1)]" },
      { keys: ["fiis"], label: "fiis", colorClass: "bg-[var(--cat-2)]" },
    ]);
  });

  it("o setor mantém a cor quando o filtro tira os outros", () => {
    const every = ["", "Energia", "Papel", "Tijolo"];
    const all = parts(
      every.map((key) => row("2026-01", key, "10.00")),
      "sector",
      every,
    );
    const onlyBricks = parts([row("2026-01", "Tijolo", "10.00")], "sector", every);

    expect(all.map((p) => p.label)).toEqual(["Sem setor", "Energia", "Papel", "Tijolo"]);
    expect(onlyBricks[0].colorClass).toBe(all[3].colorClass);
  });

  it("normal e subscrição têm cor fixa, mesmo quando só uma delas aparece", () => {
    const both = parts(
      [row("2026-01", "subscription", "2.00"), row("2026-01", "main", "10.00")],
      "origin",
    );
    const onlyReceipt = parts([row("2026-01", "subscription", "2.00")], "origin");

    expect(both.map((p) => p.keys[0])).toEqual(["main", "subscription"]);
    expect(onlyReceipt[0].colorClass).toBe(both[1].colorClass);
    expect(both[0].colorClass).not.toBe(both[1].colorClass);
  });

  it("o código mantém a cor da posição na lista completa de códigos", () => {
    const every = ["KNRI11", "KNRI12", "KNRI13"];
    const all = parts(
      every.map((key) => row("2026-01", key, "10.00")),
      "code",
      [],
      every,
    );
    const onlyThird = parts([row("2026-01", "KNRI13", "10.00")], "code", [], every);

    expect(all).toHaveLength(3);
    expect(onlyThird[0].colorClass).toBe(all.find((p) => p.keys[0] === "KNRI13")?.colorClass);
  });

  it("com mais de 7 setores, os menores viram Demais e nenhuma cor se repete", () => {
    const every = Array.from({ length: 9 }, (_, i) => `S${i}`);
    const found = parts(
      every.map((key, i) => row("2026-01", key, `${i + 1}.00`)),
      "sector",
      every,
    );

    expect(found).toHaveLength(8);
    expect(new Set(found.map((p) => p.colorClass)).size).toBe(8);
    expect(found[7]).toMatchObject({ label: "Demais", keys: ["S1", "S0"] });
  });

  it("um só grupo sem cor própria fica com o nome dele, em cinza", () => {
    expect(parts([row("2026-01", "cripto", "1.00")], "class")).toEqual([
      { keys: ["cripto"], label: "cripto", colorClass: "bg-[var(--cat-other)]" },
    ]);
  });
});

describe("monthParts", () => {
  it("valor e % do mês; mês sem provento da parte fica sem %", () => {
    const rows = [
      row("2026-01", "Papel", "10.00"),
      row("2026-01", "Tijolo", "20.00"),
      row("2026-02", "Tijolo", "5.00"),
      row("2026-02", "Papel", "9.00", "USD"),
    ];
    const found = parts(rows, "sector", ["Papel", "Tijolo"]);
    const months = rowsByMonth({ month_split: rows }, "BRL");
    const of = (month: string) => monthParts(months.get(month) ?? [], found);

    expect(of("2026-01")).toEqual([
      { amount: "10.00", percent: "33.33" },
      { amount: "20.00", percent: "66.67" },
    ]);
    expect(of("2026-02")).toEqual([
      { amount: "0.00", percent: null },
      { amount: "5.00", percent: "100.00" },
    ]);
    expect(of("2026-03")[0].percent).toBeNull();
  });
});
