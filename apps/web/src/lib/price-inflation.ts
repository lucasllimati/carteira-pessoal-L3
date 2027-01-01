/** Textos e contas da tela de Inflação. */
import type { Basket, BasketItem, PriceGroup } from "@/lib/api";

import { toChartNumber } from "./format";

export const GROUP_NAMES: Record<PriceGroup, string> = {
  food: "Alimentação e bebidas",
  housing: "Habitação",
  household: "Artigos de residência",
  clothing: "Vestuário",
  transport: "Transportes",
  health: "Saúde e cuidados pessoais",
  personal: "Despesas pessoais",
  education: "Educação",
  communication: "Comunicação",
  general: "Sem grupo certo (usa o IPCA geral)",
};

const PCT = new Intl.NumberFormat("pt-BR", {
  minimumFractionDigits: 1,
  maximumFractionDigits: 2,
  signDisplay: "exceptZero",
});
export const pctText = (value: string | number) =>
  `${PCT.format(typeof value === "number" ? value : toChartNumber(value))}%`;

/** O bolso da pessoa contra o país, em uma frase. */
export function ownText(own: string, official: string): string {
  const gap = toChartNumber(own) - toChartNumber(official);
  const points = Math.abs(gap).toLocaleString("pt-BR", { maximumFractionDigits: 1 });
  if (points === "0") return "Os preços do que você compra subiram igual à média do país.";
  const unit = Math.abs(gap) < 1.95 ? "ponto" : "pontos";
  return `Os preços do que você compra subiram ${points} ${unit} a ${gap > 0 ? "mais" : "menos"} que a média do país.`;
}

/** Quanto a cesta mudou: desde o começo e, com mais de um ano, nos últimos 12 meses. */
export function basketChange(points: Basket["points"]): { total: number; year: number | null } {
  const at = (index: number) => toChartNumber(points[index].index);
  const last = points.length - 1;
  if (last < 1) return { total: 0, year: null };
  return {
    total: at(last) - 100,
    year: last >= 12 ? (at(last) / at(last - 12) - 1) * 100 : null,
  };
}

/** O último preço do produto contra o primeiro anotado; `null` com um preço só. */
export function itemChange(item: BasketItem): number | null {
  if (item.prices.length < 2) return null;
  const first = toChartNumber(item.prices[0].price);
  const last = toChartNumber(item.prices[item.prices.length - 1].price);
  return (last / first - 1) * 100;
}
