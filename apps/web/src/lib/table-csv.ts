/**
 * O que uma tela mostra, em CSV para o Excel em português: ponto e vírgula, vírgula decimal e
 * BOM (sem ele, os acentos saem trocados). Montado no navegador; nada é enviado.
 */
import { csvCell } from "./csv";

/** `number`: decimal da API ("1234.5"); `date`: AAAA-MM-DD, que o Excel reconhece. */
export type Column<T> = {
  label: string;
  kind?: "text" | "number" | "date";
  of: (row: T) => string | null | undefined;
};

const DECIMAL = /^-?\d+(\.\d+)?$/;
const ISO_DAY = /^(\d{4})-(\d{2})-(\d{2})$/;

/** Número vira número no Excel, inclusive o negativo; o que não for número cai no texto. */
function cell(value: string | null | undefined, kind: Column<unknown>["kind"]): string {
  if (value === null || value === undefined) return "";
  if (kind === "number" && DECIMAL.test(value)) return value.replace(".", ",");
  const day = kind === "date" ? ISO_DAY.exec(value) : null;
  return day ? `${day[3]}/${day[2]}/${day[1]}` : csvCell(value);
}

export function tableCsv<T>(columns: readonly Column<T>[], rows: readonly T[]): string {
  const lines = [
    columns.map((column) => csvCell(column.label)),
    ...rows.map((row) => columns.map((column) => cell(column.of(row), column.kind))),
  ];
  return `\ufeff${lines.map((line) => line.join(";")).join("\r\n")}\r\n`;
}

/** "carteira-posicoes-2026-12-26.csv". */
export const csvName = (screen: string, day: string) => `carteira-${screen}-${day}.csv`;
