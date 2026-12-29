/** As contas de tela da conta em dólar: o dólar médio pago, a prévia e as linhas do gráfico. */
import type { IndexSeries } from "@/components/charts/index-chart";

import type { Conversion, DollarPoint } from "./api";
import { fromCents, ratio, subtractMoney, sumMoney, toCents } from "./decimal";
import { type CurrencyCode, formatMoney, toChartNumber } from "./format";

/** Uma visão por medida: preço do dólar e dinheiro nunca dividem o mesmo eixo. */
export type ChartKind = "value" | "rate" | "costs";

const HIDDEN = "••••";
const EMPTY = "—";

export const rateText = (rate: string | null): string =>
  rate === null ? EMPTY : `R$ ${Number(rate).toFixed(4).replace(".", ",")}`;

/** Reais por dólar de todas as compras juntas, com IOF e taxa; nulo sem nenhuma. */
export function averagePaid(conversions: readonly Conversion[]): string | null {
  const bought = conversions.filter((c) => c.side === "buy");
  if (bought.length === 0) return null;
  return ratio(sumMoney(bought.map((c) => c.brl)), sumMoney(bought.map((c) => c.usd)), 4);
}

/** O que as conversões custaram; `spread` nulo quando falta a PTAX de alguma. */
export function conversionCosts(conversions: readonly Conversion[]) {
  const spreads = conversions.map((c) => c.spread).filter((v): v is string => v !== null);
  return {
    iof: sumMoney(conversions.map((c) => c.iof)),
    fee: sumMoney(conversions.map((c) => c.fee)),
    spread: spreads.length === conversions.length ? sumMoney(spreads) : null,
  };
}

/** O que sobra para virar dólar e o dólar de cada conta, enquanto a pessoa digita. */
export function preview(form: {
  side: "buy" | "sell";
  brl: string | null;
  usd: string | null;
  iof: string | null;
  fee: string | null;
}): { paid: string; quoted: string } | null {
  const { brl, usd, iof, fee, side } = form;
  if (!brl || !usd || iof === null || fee === null) return null;
  const extra = sumMoney([iof, fee]);
  // Na volta, o IOF e a taxa já saíram do que chegou.
  const clean = side === "buy" ? subtractMoney(brl, extra) : sumMoney([brl, extra]);
  const [paid, quoted] = [ratio(brl, usd, 4), ratio(clean, usd, 4)];
  if (paid === null || quoted === null || toCents(clean) <= BigInt(0)) return null;
  return { paid, quoted };
}

type Line = { key: string; name: string; color: string; pick: (p: DollarPoint) => string | null };

const VALUE: Record<CurrencyCode, Line[]> = {
  BRL: [
    { key: "worth", name: "Vale", color: "var(--cat-1)", pick: (p) => p.worth_brl },
    { key: "put", name: "Você colocou", color: "var(--cat-2)", pick: (p) => p.put_brl },
  ],
  USD: [
    { key: "worth", name: "Vale", color: "var(--cat-1)", pick: (p) => p.worth_usd },
    { key: "put", name: "Você colocou", color: "var(--cat-2)", pick: (p) => p.put_usd },
  ],
};
// A cor é da linha, não da ordem: desligar uma não repinta as outras.
const COSTS: Line[] = [
  { key: "iof", name: "IOF", color: "var(--cat-1)", pick: (p) => p.iof },
  { key: "fee", name: "Taxa da corretora", color: "var(--cat-2)", pick: (p) => p.fee },
  { key: "spread", name: "Câmbio da corretora", color: "var(--cat-3)", pick: (p) => p.spread },
  { key: "withheld", name: "Retido lá fora", color: "var(--cat-4)", pick: (p) => p.withheld },
  { key: "tax", name: "Imposto daqui (estimado)", color: "var(--cat-5)", pick: (p) => p.tax },
];

/** O dólar pago em cada ponto: as conversões desde o ponto anterior, juntas. */
function paidAt(points: readonly DollarPoint[], conversions: readonly Conversion[]) {
  const days = points.map((p) => p.date);
  const found = new Map<number, { brl: bigint; usd: bigint }>();
  for (const item of conversions) {
    if (item.side !== "buy") continue;
    const at = days.findIndex((day) => day >= item.converted_on);
    if (at < 0) continue;
    const old = found.get(at) ?? { brl: BigInt(0), usd: BigInt(0) };
    found.set(at, { brl: old.brl + toCents(item.brl), usd: old.usd + toCents(item.usd) });
  }
  return points.map((_, i) => {
    const sum = found.get(i);
    return sum ? ratio(fromCents(sum.brl), fromCents(sum.usd), 4) : null;
  });
}

/** As linhas de uma visão; a que não tem dado nenhum não aparece. */
export function chartLines(
  kind: ChartKind,
  currency: CurrencyCode,
  points: readonly DollarPoint[],
  conversions: readonly Conversion[],
  hidden: boolean,
): IndexSeries[] {
  if (kind === "rate") {
    const paid = paidAt(points, conversions);
    const lines: IndexSeries[] = [
      {
        key: "official",
        name: "Dólar oficial",
        color: "var(--cat-1)",
        main: true,
        values: points.map((p) => (p.official === null ? null : toChartNumber(p.official))),
        texts: points.map((p) => rateText(p.official)),
      },
      {
        key: "paid",
        name: "O que você pagou",
        color: "var(--cat-2)",
        dots: true,
        values: paid.map((v) => (v === null ? null : toChartNumber(v))),
        // O preço que a pessoa pagou é dela: some com os valores ocultos.
        texts: paid.map((v) => (v !== null && hidden ? HIDDEN : rateText(v))),
      },
    ];
    return lines.filter((s) => s.values.some((v) => v !== null));
  }
  const of = kind === "costs" ? "BRL" : currency;
  return (kind === "costs" ? COSTS : VALUE[currency])
    .map((line): IndexSeries => {
      const picked = points.map(line.pick);
      return {
        key: line.key,
        name: line.name,
        color: line.color,
        main: line.key === "worth",
        values: picked.map((v) => (v === null ? null : toChartNumber(v))),
        texts: picked.map((v) => (v === null ? EMPTY : formatMoney(v, of, hidden))),
      };
    })
    .filter((s) => s.values.some((v) => v !== null && (kind === "value" || v !== 0)));
}
