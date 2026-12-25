/**
 * Corretora de cada compra ou venda: a lista do campo, as de um ativo e o filtro do extrato. É só um
 * nome para a pessoa se achar: não entra em posição, preço médio nem imposto.
 */
import type { TradeItem } from "./api";

type WithBroker = Pick<TradeItem, "institution" | "ticker" | "trade_date" | "created_at">;

/** Nomes curtos que a API também conhece (`domain/brokers.py`), para a lista do campo. */
export const KNOWN_BROKERS = [
  "Ágora",
  "Avenue",
  "Banco do Brasil",
  "Bradesco",
  "BTG Pactual",
  "C6 Bank",
  "Caixa",
  "Charles Schwab",
  "Clear",
  "Genial",
  "Inter",
  "Interactive Brokers",
  "Itaú",
  "Nomad",
  "Nubank",
  "NuInvest",
  "Órama",
  "Rico",
  "Safra",
  "Santander",
  "Toro",
  "Warren",
  "XP",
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

const plain = (text: string) => text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();

/** O nome da lista igual ao digitado, sem contar maiúsculas e acentos ("xp" → "XP"): duas
 * grafias da mesma corretora virariam duas no filtro e nos gráficos. */
export function sameBroker(typed: string, options: readonly string[]): string {
  return options.find((option) => plain(option) === plain(typed)) ?? typed;
}

/** "XP", "XP e Inter", "XP, Inter e Rico". */
export const joinNames = (names: readonly string[]): string =>
  new Intl.ListFormat("pt-BR", { type: "conjunction" }).format(names);

/** As corretoras das compras e vendas de um ativo, para o campo do cadastro dele. */
export type AssetBrokers = {
  /** Lançamentos do ativo. */
  ids: string[];
  /** Os que ainda não têm corretora. */
  missing: string[];
  /** As que aparecem, da mais usada à menos usada. */
  names: string[];
};

export function assetBrokers(
  trades: readonly (WithBroker & Pick<TradeItem, "id">)[],
  ticker: string,
): AssetBrokers {
  const own = trades.filter((trade) => trade.ticker === ticker);
  return {
    ids: own.map((trade) => trade.id),
    missing: own.filter((trade) => !trade.institution).map((trade) => trade.id),
    names: usedBrokers(own),
  };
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
