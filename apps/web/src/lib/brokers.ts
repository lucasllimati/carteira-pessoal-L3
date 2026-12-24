/**
 * Corretora de cada compra ou venda: as sugestões do campo e o filtro do extrato. É só um
 * nome para a pessoa se achar: não entra em posição, preço médio nem imposto.
 */
import type { TradeItem } from "./api";

type WithBroker = Pick<TradeItem, "institution" | "ticker" | "trade_date" | "created_at">;

/** Nomes curtos que a API também conhece (`domain/brokers.py`), para sugerir no campo. */
export const KNOWN_BROKERS = [
  "XP",
  "Rico",
  "BTG Pactual",
  "Inter",
  "NuInvest",
  "Clear",
  "Itaú",
  "Ágora",
  "Toro",
  "Genial",
  "C6 Bank",
  "Nomad",
  "Avenue",
  "Charles Schwab",
  "Interactive Brokers",
];

/** As já usadas na carteira, da mais usada à menos usada (empate: ordem alfabética). */
export function usedBrokers(trades: readonly WithBroker[]): string[] {
  const times = new Map<string, number>();
  for (const { institution } of trades) {
    if (institution) times.set(institution, (times.get(institution) ?? 0) + 1);
  }
  return [...times]
    .sort(([a, x], [b, y]) => y - x || a.localeCompare(b, "pt-BR"))
    .map(([name]) => name);
}

/** Sugestões do campo: as que a pessoa já usa primeiro, depois as conhecidas. */
export function brokerOptions(trades: readonly WithBroker[]): string[] {
  return [...new Set([...usedBrokers(trades), ...KNOWN_BROKERS])];
}

/** A corretora do lançamento mais novo do ativo que tem uma; sem nenhum, `null`. */
export function lastBroker(trades: readonly WithBroker[], ticker: string): string | null {
  const code = ticker.trim().toUpperCase();
  let found: WithBroker | null = null;
  for (const trade of trades) {
    if (trade.ticker !== code || !trade.institution) continue;
    const newer =
      found === null ||
      trade.trade_date > found.trade_date ||
      (trade.trade_date === found.trade_date && trade.created_at > found.created_at);
    if (newer) found = trade;
  }
  return found?.institution ?? null;
}

/** Filtro "Corretora": todas, sem corretora ou uma delas. */
export type BrokerFilter = { kind: "all" } | { kind: "none" } | { kind: "one"; name: string };

/** O valor do `<select>` (o nome leva um prefixo: "none" pode ser o nome de alguém). */
export function brokerFilterValue(filter: BrokerFilter): string {
  return filter.kind === "one" ? `=${filter.name}` : filter.kind;
}

export function brokerFilterFrom(value: string): BrokerFilter {
  if (value.startsWith("=")) return { kind: "one", name: value.slice(1) };
  return { kind: value === "none" ? "none" : "all" };
}

export function matchesBroker(
  trade: Pick<TradeItem, "institution">,
  filter: BrokerFilter,
): boolean {
  if (filter.kind === "all") return true;
  return filter.kind === "none" ? !trade.institution : trade.institution === filter.name;
}
