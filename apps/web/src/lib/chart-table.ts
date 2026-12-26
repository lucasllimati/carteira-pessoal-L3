/**
 * A tabela de um gráfico: total e média no rodapé e o arquivo para a planilha. Os gráficos
 * recebem textos prontos ("R$ 1.234,56"); aqui eles voltam a ser o decimal exato, em texto,
 * e as contas são em centavos (`decimal.ts`), nunca em `number`.
 */
import { divideMoney, sumMoney } from "./decimal";
import type { Column } from "./table-csv";

export type ChartRow = { title: string; cells: string[] };
/** O que somar e tirar a média, pela posição da coluna de números (0 = a primeira). */
export type ChartFooter<C> = {
  total?: number[];
  mean?: number[];
  /** Os períodos que entram na média (padrão: todos). */
  counts?: (column: C) => boolean;
  /** "mês", "meses": para dizer de quantos é a média. */
  unit?: [string, string];
};

const MONEY =
  /^([-−])?\s*(R\$|US\$)?\s*([-−])?\s*(\d{1,3}(?:\.\d{3})*|\d+)(?:,(\d{1,2}))?(?=$| \()/;

/** "R$ 1.234,50 (…)" → "1234.50"; o que não começa com um valor em dinheiro, `null`. */
export function moneyOf(text: string): string | null {
  const match = MONEY.exec(text.replace(/\u00a0/g, " ").trim());
  if (!match) return null;
  const sign = match[1] || match[3] ? "-" : "";
  return `${sign}${match[4].replace(/\./g, "")}.${(match[5] ?? "").padEnd(2, "0")}`;
}

/** Uma linha do rodapé: um valor por coluna, `null` onde ela não se aplica. */
export function footerValues(
  rows: readonly ChartRow[],
  wanted: readonly number[],
  divide: boolean,
): (string | null)[] {
  const width = Math.max(0, ...rows.map((r) => r.cells.length));
  return Array.from({ length: width }, (_, i) => {
    if (!wanted.includes(i) || rows.length === 0) return null;
    const known = rows.map((r) => moneyOf(r.cells[i] ?? "")).filter((v) => v !== null);
    if (known.length === 0) return null;
    return divide ? divideMoney(sumMoney(known), rows.length) : sumMoney(known);
  });
}

/** As colunas do arquivo: dinheiro sai como número, com a moeda no cabeçalho. */
export function sheetColumns(
  first: string,
  names: readonly string[],
  rows: readonly ChartRow[],
): Column<ChartRow>[] {
  const symbolOf = (i: number) => {
    const cells = rows.map((r) => r.cells[i] ?? "");
    return ["US$", "R$"].find((symbol) => cells.some((cell) => cell.includes(symbol)));
  };
  return [
    { label: first, of: (row) => row.title },
    ...names.map((name, i): Column<ChartRow> => {
      const symbol = symbolOf(i);
      return {
        label: symbol ? `${name} (${symbol})` : name,
        kind: symbol ? "number" : "text",
        of: (row) => {
          const cell = row.cells[i] ?? "";
          // "R$ 10,00 (lançado R$ 5,00)" fica inteiro: o detalhe não cabe num número.
          return symbol && !cell.includes("(") ? (moneyOf(cell) ?? cell) : cell;
        },
      };
    }),
  ];
}

/** Um pedaço do nome do arquivo, sem acento nem sinal: "compras-e-vendas-por-mes". */
export function fileSlug(text: string): string {
  return (
    text
      .split(",")[0]
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .slice(0, 50)
      .replace(/^-+|-+$/g, "") || "grafico"
  );
}
