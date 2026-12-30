/** Tela Comparar: quais ativos estão lado a lado e as linhas que só a carteira sabe. */
import type { Position } from "./api";
import { formatMoney, formatPercent, formatPrice, formatShare } from "./format";

export const MAX_SIDE = 5;
const CODE = /^[A-Z0-9][A-Z0-9.-]{0,11}$/;
const NONE = "—";

/**
 * Os códigos da URL (`?ativos=ITSA4,WEGE3`, ou `?a=` e `?b=` dos links antigos). Com um só, o
 * maior da mesma classe entra ao lado; sem nenhum, os dois maiores.
 */
export function comparedCodes(
  positions: readonly Position[],
  params: { get: (name: string) => string | null },
): string[] {
  const asked = [...(params.get("ativos") ?? "").split(","), params.get("a"), params.get("b")]
    .map((code) => code?.trim().toUpperCase() ?? "")
    .filter((code) => CODE.test(code));
  const codes = [...new Set(asked)].slice(0, MAX_SIDE);
  if (codes.length > 1 || params.get("ativos") !== null) return codes;
  const sorted = [...positions].sort((x, y) => Number(y.weight_pct) - Number(x.weight_pct));
  const first = codes[0] ?? sorted[0]?.ticker;
  if (first === undefined) return [];
  const kind = positions.find((p) => p.ticker === first)?.asset_class;
  const others = sorted.filter((p) => p.ticker !== first);
  const second = others.find((p) => p.asset_class === kind) ?? others[0];
  return second ? [first, second.ticker] : [first];
}

/** Põe um código na lista, ou diz por que não dá. */
export function withCode(codes: string[], typed: string): string[] | string {
  const code = typed.trim().toUpperCase();
  if (!CODE.test(code)) return "Informe o código do ativo, como WEGE3.";
  if (codes.includes(code)) return `${code} já está na comparação.`;
  if (codes.length >= MAX_SIDE) return `Cabem até ${MAX_SIDE} ativos. Tire um para pôr outro.`;
  return [...codes, code];
}

/** O que a pessoa tem de cada um; vazio quando nenhum está na carteira. */
export function ownLines(
  codes: readonly string[],
  positions: readonly Position[],
  hidden: boolean,
): { label: string; hint: string; values: string[] }[] {
  const mine = codes.map((code) => positions.find((p) => p.ticker === code) ?? null);
  if (mine.every((p) => p === null)) return [];
  const line = (label: string, hint: string, of: (p: Position) => string | null) => ({
    label,
    hint,
    values: mine.map((p) => (p && of(p)) ?? NONE),
  });
  return [
    line("Você tem", "Valor de mercado, ou o custo sem cotação", (p) =>
      formatMoney(p.market_value ?? p.total_cost, p.currency, hidden),
    ),
    line("Peso na carteira", "", (p) => formatShare(p.weight_pct, hidden)),
    line("Seu preço médio", "", (p) => formatPrice(p.average_cost, p.currency)),
    line("Seu retorno total", "Preço e proventos, desde a compra", (p) =>
      p.total_return_pct === null ? null : formatPercent(p.total_return_pct, hidden),
    ),
    line("Proventos que recebeu", "", (p) => formatMoney(p.income_received, p.currency, hidden)),
  ];
}
