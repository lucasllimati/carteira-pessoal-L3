/** "Atualizar os saldos": o valor que o app já sabe de cada investimento com saldo parado. */
import type { Holding } from "./api";
import { staleHoldings } from "./holdings";

export type BalanceSource = "fund" | "treasury" | "curve";

export type BalanceUpdate = {
  id: string;
  name: string;
  value: string;
  /** O dia a que o valor se refere (AAAA-MM-DD). */
  day: string;
  source: BalanceSource;
  /** Preço publicado (cota da CVM, Tesouro); a taxa combinada é só uma estimativa. */
  official: boolean;
  previous: string;
};

/** O preço publicado vale mais que a estimativa; um dia já coberto pelo saldo não volta. */
function known(
  holding: Holding,
  today: string,
): Pick<BalanceUpdate, "value" | "day" | "source"> | null {
  const published = [
    { quote: holding.fund_quote, source: "fund" as const },
    { quote: holding.treasury_quote, source: "treasury" as const },
  ].find((item) => item.quote);
  if (published?.quote)
    return {
      value: published.quote.value,
      day: published.quote.base_date,
      source: published.source,
    };
  const estimate = holding.projection?.value_today;
  return estimate ? { value: estimate, day: today, source: "curve" } : null;
}

export function balanceUpdates(
  holdings: Holding[],
  today: string,
): { ready: BalanceUpdate[]; missing: string[] } {
  const ready: BalanceUpdate[] = [];
  const missing: string[] = [];
  for (const holding of staleHoldings(holdings, today)) {
    const found = holding.currency === "BRL" ? known(holding, today) : null;
    if (!found || (holding.as_of !== null && found.day <= holding.as_of)) {
      missing.push(holding.name);
      continue;
    }
    ready.push({
      id: holding.id,
      name: holding.name,
      previous: holding.current_value,
      official: found.source !== "curve",
      ...found,
    });
  }
  return { ready, missing };
}
