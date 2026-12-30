/**
 * O filtro único de Proventos: tipo, classe e ativo escolhidos no topo valem para a tela toda.
 * Lista vazia = tudo.
 */
import type { IncomeEventItem, IncomeKind, IncomeOutlookMonth, IncomeOverview } from "./api";
import { sumMoney } from "./decimal";

export type IncomePicks = { kinds: IncomeKind[]; classes: string[]; tickers: string[] };
export const NO_PICKS: IncomePicks = { kinds: [], classes: [], tickers: [] };

export const pickCount = (picks: IncomePicks) =>
  picks.kinds.length + picks.classes.length + picks.tickers.length;

const allowed = <T>(chosen: readonly T[], value: T) =>
  chosen.length === 0 || chosen.includes(value);

/** Sem `kind` (a projeção junta dividendo e JCP), o tipo não decide. */
export const picked = (
  picks: IncomePicks,
  item: { ticker: string; classKey: string; kind?: IncomeKind },
) =>
  allowed(picks.tickers, item.ticker) &&
  allowed(picks.classes, item.classKey) &&
  (item.kind === undefined || allowed(picks.kinds, item.kind));

/** De qual ativo é cada código (KNRI13 conta em KNRI11) e de qual classe é cada ativo. */
export function incomeNames(
  tickers: IncomeOverview["tickers"],
  positions: readonly { ticker: string; asset_class: string }[],
) {
  const main = new Map(tickers.flatMap((t) => (t.parts ?? []).map((p) => [p.ticker, t.ticker])));
  const classes = new Map(positions.map((p) => [p.ticker, p.asset_class]));
  for (const t of tickers) if (t.class_key) classes.set(t.ticker, t.class_key);
  return {
    mainOf: (ticker: string) => main.get(ticker) ?? ticker,
    classOf: (ticker: string) => classes.get(ticker) ?? "outros",
  };
}

/** Os meses da projeção só com alguns ativos, com os totais refeitos. */
export function outlookOf(
  months: readonly IncomeOutlookMonth[],
  keep: (ticker: string) => boolean,
): IncomeOutlookMonth[] {
  return months.map((month) => {
    const assets = month.assets.filter((asset) => keep(asset.ticker));
    const sum = (key: "recorded" | "estimated" | "announced" | "expected" | "low" | "eventual") =>
      sumMoney(assets.map((asset) => asset[key]));
    return {
      ...month,
      assets,
      recorded: sum("recorded"),
      estimated: sum("estimated"),
      announced: sum("announced"),
      expected: sum("expected"),
      low: sum("low"),
      eventual: sum("eventual"),
    };
  });
}

/** O que já caiu, somado do extrato: as mesmas janelas dos números da API. */
export function receivedSums(events: readonly IncomeEventItem[], today: string) {
  const sum = (keep: (e: IncomeEventItem) => boolean) =>
    sumMoney(events.filter(keep).map((e) => e.amount));
  const [month, year] = [today.slice(0, 7), today.slice(0, 4)];
  const yearAgo = `${Number(year) - 1}${month.slice(4)}`;
  const past = (e: IncomeEventItem) => e.pay_date <= today;
  return {
    thisMonth: sum((e) => past(e) && e.pay_date.startsWith(month)),
    thisYear: sum((e) => past(e) && e.pay_date.startsWith(year)),
    lastYear: sum((e) => e.pay_date.startsWith(String(Number(year) - 1))),
    /** Os 12 meses antes do mês em curso. */
    closedYear: sum((e) => e.pay_date.slice(0, 7) >= yearAgo && e.pay_date.slice(0, 7) < month),
    total: sum(past),
    upcoming: sum((e) => !past(e)),
  };
}
