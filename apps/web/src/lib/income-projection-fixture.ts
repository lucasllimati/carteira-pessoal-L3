import type { IncomeOutlookAsset, IncomeOutlookMonth } from "./api";
import { sumMoney } from "./decimal";

/** Um ativo num mês da projeção, só para testes. */
export const outlookAsset = (over: Partial<IncomeOutlookAsset> = {}): IncomeOutlookAsset => ({
  ticker: "ITSA4",
  currency: "BRL",
  quantity: "100",
  recorded: "0.00",
  estimated: "0.00",
  announced: "0.00",
  expected: "0.00",
  low: "0.00",
  eventual: "0.00",
  projected: "0.00",
  projected_low: "0.00",
  per_share: null,
  ...over,
});

/** O mês com os totais somados dos ativos, como a API devolve. */
export function outlookMonth(month: string, ...assets: IncomeOutlookAsset[]): IncomeOutlookMonth {
  const sum = (pick: (a: IncomeOutlookAsset) => string) => sumMoney(assets.map(pick));
  return {
    month,
    currency: assets[0]?.currency ?? "BRL",
    recorded: sum((a) => a.recorded),
    estimated: sum((a) => a.estimated),
    announced: sum((a) => a.announced),
    expected: sum((a) => a.expected),
    low: sum((a) => a.low),
    eventual: sum((a) => a.eventual),
    assets,
  };
}
