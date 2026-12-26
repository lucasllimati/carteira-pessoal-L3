/**
 * Classe criada pela pessoa (ADR 0035): em pesos, metas e posições ela conta separada da
 * classe-base; imposto, proventos e histórico seguem a base (`asset_class`). A chave é o id
 * da classe criada ou o nome da fixa ("acoes"); nunca um nome digitado.
 */
import type { AssetClass, CustomClass } from "./api";
import { CLASS_COLOR, CLASS_LABEL, CLASSES_BY_CURRENCY } from "./classes";
import type { CurrencyCode } from "./format";

export type ClassKey = string;

/** O que a API devolve em posições, classes, metas e investimentos. */
export type Classed = {
  asset_class: AssetClass;
  custom_class?: { id: string; name: string } | null;
};

export const classKey = (item: Classed): ClassKey => item.custom_class?.id ?? item.asset_class;
export const classNameOf = (item: Classed): string =>
  item.custom_class?.name ?? CLASS_LABEL[item.asset_class];
/** A criada usa um tom mais escuro (claro, no tema escuro) da cor da base: parentes, mas distintas. */
export const classColor = (item: Classed): string => {
  const base = CLASS_COLOR[item.asset_class];
  return item.custom_class ? `color-mix(in oklab, ${base} 55%, var(--ink))` : base;
};

/** Todas as classes da moeda, cada criada logo depois da classe-base dela. */
export function classOptions(
  currency: CurrencyCode,
  custom: readonly CustomClass[] = [],
  order: readonly AssetClass[] = CLASSES_BY_CURRENCY[currency],
): Classed[] {
  return order.flatMap((base) => [
    { asset_class: base, custom_class: null },
    ...custom
      .filter((c) => c.currency === currency && c.base_class === base)
      .map(({ id, name }) => ({ asset_class: base, custom_class: { id, name } })),
  ]);
}

/** Sugestões prontas do formulário "Nova classe": nome e classe-base (de qual segue o imposto). */
export const CLASS_IDEAS: Record<CurrencyCode, { name: string; base: AssetClass }[]> = {
  BRL: [
    { name: "Previdência", base: "outros" },
    { name: "Ouro e commodities", base: "etfs" },
    { name: "ETFs de cripto", base: "etfs" },
  ],
  USD: [
    { name: "Renda fixa no exterior", base: "etfs_exterior" },
    { name: "Ouro e commodities", base: "etfs_exterior" },
    { name: "ETFs de cripto", base: "etfs_exterior" },
  ],
};
