import { describe, expect, it } from "vitest";

import type { NoteLine, NotesPreview } from "./api";
import {
  applyLabel,
  assignments,
  batchLimit,
  defaultLaunches,
  launchAll,
  launchProblem,
  missingSummary,
  missingText,
  choose,
  defaultChoices,
  needsAttention,
  readable,
  takenElsewhere,
  tally,
  withheldText,
} from "./brokerage";

function line(status: NoteLine["status"], ...trades: string[]): NoteLine {
  return {
    side: "buy",
    ticker: null,
    title: "EMPRESA INVENTADA ON",
    quantity: "10",
    price: "10",
    value: "100.00",
    fee: "1.00",
    status,
    reason: status === "missing" ? "no_trades" : null,
    trade_ids: trades,
    previous_trade_id: null,
    near: false,
    suggested_ticker: null,
  };
}

function preview(...lines: NoteLine[]): NotesPreview {
  const note = {
    key: "n1",
    file: 0,
    number: "1",
    trade_date: "2026-03-10",
    settlement_date: "2026-03-12",
    costs: "1.00",
    withheld: "0.00",
    withheld_retained: true,
    applied: false,
    lines,
  };
  return { files: [{ notes: 1, error: null, code: null }], notes: [note], trades: [], errors: [] };
}

describe("escolhas da nota", () => {
  it("começa com o que casou sozinho e deixa o resto para a pessoa", () => {
    const found = preview(line("matched", "a"), line("ambiguous", "b", "c"), line("missing"));

    const choices = defaultChoices(found);

    expect(assignments(found, choices)).toEqual([{ note: "n1", line: 0, trade_id: "a" }]);
  });

  it("numa nota já aplicada, traz a escolha feita antes", () => {
    const found = preview({ ...line("ambiguous", "b", "c"), previous_trade_id: "c" });

    expect(assignments(found, defaultChoices(found))).toEqual([
      { note: "n1", line: 0, trade_id: "c" },
    ]);
  });

  it("leva junto as linhas que a B3 juntou num lançamento só", () => {
    const found = preview(line("matched", "a"), line("matched", "a"));

    const skipped = choose(found, defaultChoices(found), "n1", 1, "");
    const back = choose(found, skipped, "n1", 0, "a");

    expect(assignments(found, skipped)).toEqual([]);
    expect(assignments(found, back)).toHaveLength(2);
  });

  it("não oferece duas vezes o mesmo lançamento", () => {
    const found = preview(line("ambiguous", "a", "b"), line("ambiguous", "a", "b"));

    const choices = choose(found, defaultChoices(found), "n1", 0, "a");

    expect(takenElsewhere(found, choices, "n1", 1)).toEqual(new Set(["a"]));
    expect(takenElsewhere(found, choices, "n1", 0)).toEqual(new Set());
  });

  it("não bloqueia o lançamento das linhas do mesmo grupo", () => {
    const found = preview(line("matched", "a"), line("matched", "a"));

    expect(takenElsewhere(found, defaultChoices(found), "n1", 0)).toEqual(new Set());
  });
});

describe("vários arquivos de uma vez", () => {
  const files = (...sizes: number[]) => sizes.map((size, i) => ({ name: `${i}.pdf`, size }));
  const MB = 1024 * 1024;

  it("barra o envio que passa dos limites antes de mandar", () => {
    expect(batchLimit(files(MB, MB))).toBeNull();
    expect(batchLimit(files(...Array<number>(100).fill(100 * 1024)))).toBeNull();
    expect(batchLimit(files(...Array<number>(101).fill(1)))).toContain("100");
    expect(batchLimit(files(1, 3 * MB))).toContain("1.pdf");
    expect(batchLimit(files(...Array<number>(22).fill(1.9 * MB)))).toContain("40 MB");
  });

  it("grava só com os arquivos que a prévia leu, na mesma ordem", () => {
    const found: NotesPreview = {
      ...preview(),
      files: [
        { notes: 1, error: null, code: null },
        { notes: 0, error: "Senha do PDF incorreta.", code: "wrong_password" },
        { notes: 0, error: null, code: null },
      ],
    };

    expect(readable(["a", "b", "c"], found)).toEqual(["a", "c"]);
  });

  it("conta o que casou, o que pede escolha e o que falta", () => {
    const found = preview(line("matched", "a"), line("ambiguous", "b", "c"), line("missing"));

    expect(tally(found)).toEqual({ matched: 1, ambiguous: 1, missing: 1 });
    expect(needsAttention(found.notes[0])).toBe(true);
    expect(needsAttention(preview(line("matched", "a")).notes[0])).toBe(false);
  });
});

describe("IRRF da nota", () => {
  const note = (withheld: string, retained: boolean, side: "buy" | "sell" = "sell") => ({
    withheld,
    withheld_retained: retained,
    lines: [{ ...line("matched", "a"), side }],
  });

  it("diz que foi retido quando a nota confirma", () => {
    expect(withheldText(note("0.02", true), "R$ 0,02")).toBe(
      "IRRF retido: R$ 0,02 (imposto adiantado: não entra no preço médio e abate o IR).",
    );
  });

  it("avisa que a estimativa continua quando a nota não confirma", () => {
    expect(withheldText(note("0.02", false), "R$ 0,02")).toContain(
      "a tela Imposto segue com a estimativa",
    );
  });

  it("avisa quando a nota informa zero numa venda", () => {
    expect(withheldText(note("0.00", true), "R$ 0,00")).toContain("sem estimativa");
  });

  it("não diz nada de uma compra ou de uma nota sem a linha", () => {
    expect(withheldText(note("0.00", true, "buy"), "R$ 0,00")).toBeNull();
    expect(withheldText(note("0.00", false), "R$ 0,00")).toBeNull();
  });
});

describe("por que a linha ficou sem lançamento", () => {
  const line = (reason: NoteLine["reason"]): NoteLine => ({
    side: "buy",
    ticker: "HGBS11",
    title: "FII HEDGEBS HGBS11 CI",
    quantity: "3",
    price: "174.50",
    value: "523.50",
    fee: "0.15",
    status: "missing",
    reason,
    trade_ids: [],
    previous_trade_id: null,
    near: false,
    suggested_ticker: "HGBS11",
  });
  const days = { trade_date: "2025-02-10", settlement_date: "2025-02-12" };

  it("sem negócio nos dias: diz as datas e manda importar o Excel da B3", () => {
    const text = missingText(line("no_trades"), days, false);
    expect(text).toContain("10/02/2025");
    expect(text).toContain("12/02/2025");
    expect(text).toContain("Excel da B3");
  });

  it("sem o ativo: diz qual compra falta", () => {
    expect(missingText(line("no_asset"), days, false)).toContain("nenhuma compra de HGBS11");
  });

  it("quantidade ou preço diferente: mostra o da nota e respeita ocultar valores", () => {
    expect(missingText(line("different"), days, false)).toMatch(/3 a R\$\s174,50/);
    expect(missingText(line("different"), days, true)).not.toContain("174,50");
  });

  it("sem código na nota, não põe nome de ativo na frase", () => {
    const loose = { ...line("different"), ticker: null };
    const text = missingText(loose, days, false);
    expect(text).toMatch(/^Há compra nesses dias, mas não de 3/);
    expect(text).not.toContain("HEDGEBS");
  });

  it("já usado por outra linha: pede para conferir nota repetida", () => {
    expect(missingText(line("taken"), days, false)).toContain("outra linha");
  });

  it("nada casou e nada havia nos dias: um aviso só para o envio inteiro", () => {
    const note = (trade_date: string, reason: NoteLine["reason"]) => ({
      key: trade_date,
      file: 0,
      number: "1",
      trade_date,
      settlement_date: trade_date,
      costs: "0",
      withheld: "0",
      withheld_retained: false,
      applied: false,
      lines: [line(reason)],
    });
    const preview = (reasons: NoteLine["reason"][]): NotesPreview => ({
      files: [],
      notes: reasons.map((r, i) => note(`2025-0${i + 1}-10`, r)),
      trades: [],
      errors: [],
    });
    const text = missingSummary(preview(["no_trades", "no_trades"]));
    expect(text).toContain("10/01/2025");
    expect(text).toContain("10/02/2025");
    expect(missingSummary(preview(["no_trades", "different"]))).toBeNull();
  });
});

describe("lançar pela nota", () => {
  const missing = (suggested: string | null): NoteLine => ({
    ...line("missing"),
    suggested_ticker: suggested,
  });

  it("cada linha que falta começa desmarcada, com o código sugerido", () => {
    const found = defaultLaunches(preview(line("matched", "a"), missing("TASA4"), missing(null)));

    expect(found).toEqual({
      "n1:1": { on: false, ticker: "TASA4" },
      "n1:2": { on: false, ticker: "" },
    });
  });

  it("lançar todas marca as linhas e manda o código limpo", () => {
    const loaded = preview(missing(" tasa4 "));
    const launches = launchAll(defaultLaunches(loaded));

    expect(assignments(loaded, {}, launches)).toEqual([{ note: "n1", line: 0, ticker: "TASA4" }]);
  });

  it("não manda linha marcada sem código e diz quantas faltam", () => {
    const loaded = preview(missing(null), missing(null));
    const launches = launchAll(defaultLaunches(loaded));

    expect(assignments(loaded, {}, launches)).toEqual([]);
    expect(launchProblem(launches)).toBe(
      "Falta o código do ativo de 2 negócios marcados para lançar (ex.: PETR4).",
    );
    expect(launchProblem(defaultLaunches(loaded))).toBeNull();
  });

  it("o botão diz o que vai acontecer", () => {
    expect(applyLabel(0, 0)).toBe("Nada para aplicar");
    expect(applyLabel(2, 0)).toBe("Aplicar taxas em 2 lançamentos");
    expect(applyLabel(0, 1)).toBe("Lançar 1 negócio pela nota");
    expect(applyLabel(1, 3)).toBe("Aplicar taxas em 1 lançamento e lançar 3 negócios pela nota");
  });

  it("sem negócio nos dias, a frase oferece lançar pela nota", () => {
    const days = { trade_date: "2025-02-10", settlement_date: "2025-02-12" };
    expect(missingText(missing(null), days, false)).toContain("lance pela nota");
  });
});
