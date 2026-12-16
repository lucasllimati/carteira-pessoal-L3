/**
 * Peso de um ativo na carteira inteira (revisão de 2026-12-14, item 3, opção A). O peso
 * de sempre (`weight_pct`, da API) é sobre as posições da bolsa numa moeda, e é ele que o
 * limite por ativo usa. Este aqui divide o mesmo valor (mercado, ou o custo sem cotação)
 * pelo patrimônio da moeda: bolsa + renda fixa e outros, sem a reserva (`summary.net_worth`).
 * Conta em centavos (`percentOf`), com duas casas, como o `weight_pct`.
 */
import { percentOf } from "./decimal";

type Valued = { market_value: string | null; total_cost: string };

/** Quanto a posição vale hoje: valor de mercado ou, sem cotação, o custo. */
export const positionValue = (position: Valued): string =>
  position.market_value ?? position.total_cost;

export function wholeWeight(position: Valued, netWorth: string | null): string | null {
  if (netWorth === null) return null;
  return percentOf(positionValue(position), netWorth, 2);
}
