import { describe, expect, it } from "vitest";

import { csvName, tableCsv, type Column } from "./table-csv";

type Row = { name: string; amount: string | null; day: string | null };
const COLUMNS: Column<Row>[] = [
  { label: "Nome", of: (r) => r.name },
  { label: "Valor", kind: "number", of: (r) => r.amount },
  { label: "Data", kind: "date", of: (r) => r.day },
];
const csv = (...rows: Row[]) => tableCsv(COLUMNS, rows).split("\r\n").slice(1, -1);

describe("tableCsv", () => {
  it("começa com o BOM e o cabeçalho", () => {
    expect(tableCsv(COLUMNS, [])).toBe("\ufeffNome;Valor;Data\r\n");
  });

  it("escreve número com vírgula, negativo sem apóstrofo, e a data brasileira", () => {
    expect(
      csv(
        { name: "ITSA4", amount: "1234.50", day: "2026-12-05" },
        { name: "PETR4", amount: "-7.1", day: null },
        { name: "VOO", amount: null, day: null },
      ),
    ).toEqual(["ITSA4;1234,50;05/12/2026", "PETR4;-7,1;", "VOO;;"]);
  });

  it("não deixa um texto virar fórmula, nem numa coluna de número", () => {
    expect(csv({ name: "=1+1", amount: "=2+2", day: "-x" })).toEqual(["'=1+1;'=2+2;'-x"]);
    expect(csv({ name: 'a;"b"', amount: "1", day: null })).toEqual(['"a;""b""";1;']);
  });
});

it("o nome do arquivo leva a tela e o dia", () => {
  expect(csvName("posicoes", "2026-12-26")).toBe("carteira-posicoes-2026-12-26.csv");
});
