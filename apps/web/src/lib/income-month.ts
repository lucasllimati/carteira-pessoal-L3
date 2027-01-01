/**
 * O mês em curso nos proventos: o que já caiu, o que já tem data e valor e o que ainda é
 * projeção (ADR 0057). A conta da projeção é da API (`this_month` traz só o que falta cair).
 */
import type { IncomeEventItem, IncomeOutlookMonth } from "./api";
import { sumMoney, toCents } from "./decimal";
import { basisText, certainOf, NOTHING, projectedPart } from "./income-projection";

/** O verde do recebido, mais claro quanto menos certo; o projetado ganha contorno. */
export const MONTH_SERIES = {
  received: { name: "Recebido", colorClass: "bg-series-1" },
  sure: {
    name: "Confirmado, a receber",
    colorClass: "bg-[color-mix(in_oklab,var(--series-1)_60%,var(--surface))]",
  },
  guess: {
    name: "Projeção",
    colorClass:
      "border border-dashed border-series-1 bg-[color-mix(in_oklab,var(--series-1)_22%,var(--surface))]",
  },
} as const;

export type MonthAsset = {
  ticker: string;
  received: string;
  sure: string;
  guess: string;
  total: string;
  /** O dia de cada pagamento certo que ainda vai cair. */
  days: string[];
  /** De onde saiu a projeção; `null` sem projeção. */
  why: string | null;
};
export type IncomeMonth = Pick<MonthAsset, "received" | "sure" | "guess" | "total"> & {
  assets: MonthAsset[];
};

/** `events` e `left` já na mesma moeda. `mainOf`: a que ativo pertence cada código. */
export function incomeMonth(
  events: readonly IncomeEventItem[],
  left: IncomeOutlookMonth | undefined,
  today: string,
  mainOf: (ticker: string) => string = (ticker) => ticker,
): IncomeMonth {
  const month = today.slice(0, 7);
  const here = events.filter((e) => e.pay_date.startsWith(month));
  const fell = here.filter((e) => e.pay_date <= today);
  const ahead = new Map((left?.assets ?? []).map((asset) => [asset.ticker, asset]));
  const tickers = new Set([...fell.map((e) => mainOf(e.ticker)), ...ahead.keys()]);
  const assets = [...tickers]
    .map((ticker): MonthAsset => {
      const asset = ahead.get(ticker);
      const received = sumMoney(
        fell.filter((e) => mainOf(e.ticker) === ticker).map((e) => e.amount),
      );
      const sure = asset ? certainOf(asset) : NOTHING;
      const guess = asset ? projectedPart(asset, "normal") : NOTHING;
      return {
        ticker,
        received,
        sure,
        guess,
        total: sumMoney([received, sure, guess]),
        days: here
          .filter((e) => e.pay_date > today && mainOf(e.ticker) === ticker)
          .map((e) => e.pay_date)
          .sort(),
        why: asset && guess !== NOTHING ? basisText(month, asset, "normal") : null,
      };
    })
    .filter((asset) => asset.total !== NOTHING)
    .sort((a, b) => {
      const gap = toCents(b.total) - toCents(a.total);
      return gap > 0 ? 1 : gap < 0 ? -1 : a.ticker.localeCompare(b.ticker);
    });
  const sum = (key: "received" | "sure" | "guess" | "total") =>
    sumMoney(assets.map((asset) => asset[key]));
  return {
    received: sum("received"),
    sure: sum("sure"),
    guess: sum("guess"),
    total: sum("total"),
    assets,
  };
}
