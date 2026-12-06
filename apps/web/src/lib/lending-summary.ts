/**
 * Aluguel por ativo nos últimos 12 meses: quanto cada ativo rendeu (líquido, pelas notas
 * liquidadas de `hoje - 12 meses` até hoje). Contas em centavos (`decimal.ts`).
 */
import { addDays } from "./agenda";
import { fromCents, toCents } from "./decimal";

type Settlement = {
  ticker: string;
  lender: boolean;
  settled_on: string;
  gross: string;
  net: string;
};

export type LendingTicker = { ticker: string; contracts: number; gross: string; net: string };

const ZERO = BigInt(0);

/** Só o que você emprestou rende; o que pegou emprestado não entra na soma. */
export function lendingByTicker(settlements: Settlement[], today: string): LendingTicker[] {
  const from = addDays(today, -365);
  const totals = new Map<string, { contracts: number; gross: bigint; net: bigint }>();
  for (const item of settlements) {
    if (!item.lender || item.settled_on < from || item.settled_on > today) continue;
    const total = totals.get(item.ticker) ?? { contracts: 0, gross: ZERO, net: ZERO };
    total.contracts += 1;
    total.gross += toCents(item.gross);
    total.net += toCents(item.net);
    totals.set(item.ticker, total);
  }
  return [...totals.entries()]
    .map(([ticker, t]) => ({
      ticker,
      contracts: t.contracts,
      gross: fromCents(t.gross),
      net: fromCents(t.net),
    }))
    .sort((a, b) =>
      a.net === b.net ? a.ticker.localeCompare(b.ticker) : toCents(b.net) > toCents(a.net) ? 1 : -1,
    );
}
