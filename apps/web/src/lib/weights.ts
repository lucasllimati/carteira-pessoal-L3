/** Quanto a posição vale hoje: valor de mercado ou, sem cotação, o custo. */
type Valued = { market_value: string | null; total_cost: string };

export const positionValue = (position: Valued): string =>
  position.market_value ?? position.total_cost;
