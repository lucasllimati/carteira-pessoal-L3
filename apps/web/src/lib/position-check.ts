/**
 * Confere a posição do app com a que a pessoa copiou da B3 ou da corretora. Tudo no navegador:
 * o texto colado não é enviado nem guardado.
 */
import type { Position } from "./api";

export type Pasted = { quantities: Map<string, number>; ignored: string[] };
export type Difference = { ticker: string; there: number; here: number };

const TICKER = /^[A-Z]{4}\d{1,2}F?$/;
const CODE = /^(codigo( de negociacao)?|ticker|ativo|papel)$/;
const QUANTITY = /^(quantidade|qtde?\.?|saldo)$/;

const plain = (text: string) => text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase().trim();

/** "1.234,5", "1,234.5" e "100": o último separador é o decimal, salvo grupos de três. */
export function readQuantity(raw: string): number | null {
  const text = raw.trim();
  if (!/^\d[\d.,]*$/.test(text)) return null;
  const last = Math.max(text.lastIndexOf(","), text.lastIndexOf("."));
  if (last < 0) return Number(text);
  const both = text.includes(",") && text.includes(".");
  const grouped = !both && /^\d{1,3}([.,]\d{3})+$/.test(text) && !text.startsWith("0");
  if (grouped) return Number(text.replace(/[.,]/g, ""));
  const value = Number(`${text.slice(0, last).replace(/[.,]/g, "")}.${text.slice(last + 1)}`);
  return Number.isFinite(value) ? value : null;
}

/** Com o cabeçalho da planilha, vale a coluna dele; sem ele, o primeiro número depois do código. */
export function readPasted(text: string): Pasted {
  const quantities = new Map<string, number>();
  const ignored: string[] = [];
  let columns: { code: number; quantity: number } | null = null;
  for (const line of text.split(/\r?\n/)) {
    if (!line.trim()) continue;
    const cells = (line.includes("\t") ? line.split("\t") : line.split(/;|\s+/)).map((c) =>
      c.trim(),
    );
    const code = cells.findIndex((c) => CODE.test(plain(c)));
    const quantity = cells.findIndex((c) => QUANTITY.test(plain(c)));
    if (code >= 0 && quantity >= 0) {
      columns = { code, quantity };
      continue;
    }
    const at = columns ? columns.code : cells.findIndex((c) => TICKER.test(c.toUpperCase()));
    const ticker = (cells[at] ?? "").toUpperCase();
    const amount = columns
      ? readQuantity(cells[columns.quantity] ?? "")
      : (cells
          .slice(at + 1)
          .map(readQuantity)
          .find((n) => n !== null) ?? null);
    if (!TICKER.test(ticker) || amount === null) {
      ignored.push(line.trim());
      continue;
    }
    const base = ticker.replace(/F$/, ""); // o fracionário é o mesmo papel
    quantities.set(base, (quantities.get(base) ?? 0) + amount);
  }
  return { quantities, ignored };
}

/** Só a bolsa brasileira: o que está no exterior não aparece na B3. */
export function comparePositions(
  positions: Pick<Position, "ticker" | "quantity" | "currency">[],
  pasted: Pasted,
): { same: number; different: Difference[] } {
  const here = new Map(
    positions
      .filter((p) => p.currency === "BRL" && TICKER.test(p.ticker))
      .map((p) => [p.ticker, Number(p.quantity)]),
  );
  const different: Difference[] = [];
  let same = 0;
  for (const ticker of [...new Set([...here.keys(), ...pasted.quantities.keys()])].sort()) {
    const difference = {
      ticker,
      there: pasted.quantities.get(ticker) ?? 0,
      here: here.get(ticker) ?? 0,
    };
    if (Math.abs(difference.there - difference.here) < 1e-6) same += 1;
    else different.push(difference);
  }
  return { same, different };
}
