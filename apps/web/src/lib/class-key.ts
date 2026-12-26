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
/** Quanto da cor da base fica em cada criada; o resto puxa para o texto do tema. */
const CUSTOM_TONES = [55, 30, 75];

/**
 * A criada usa um tom mais escuro (claro, no tema escuro) da cor da base: parentes, mas
 * distintas. Duas com a mesma base recebem tons diferentes, na ordem do código (`custom`
 * traz todas): a mesma classe tem a mesma cor em toda tela.
 */
export const classColor = (item: Classed, custom: readonly CustomClass[] = []): string => {
  const base = CLASS_COLOR[item.asset_class];
  const own = item.custom_class;
  if (!own) return base;
  const place = custom
    .filter((c) => c.base_class === item.asset_class)
    .map((c) => c.id)
    .sort()
    .indexOf(own.id);
  const tone = CUSTOM_TONES[Math.max(place, 0) % CUSTOM_TONES.length];
  return `color-mix(in oklab, ${base} ${tone}%, var(--ink))`;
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

/** A classe escolhida num filtro; a criada pela pessoa é de uma moeda só. */
export type ClassInCurrency = Classed & { currency?: CurrencyCode };

/** As classes destes itens (`null` = nas duas moedas), cada criada depois da base dela. */
export function heldClasses(
  items: readonly (Classed & { currency: CurrencyCode })[],
  custom: readonly CustomClass[] = [],
  currency: CurrencyCode | null = null,
): ClassInCurrency[] {
  const held = new Set(
    items.filter((item) => currency === null || item.currency === currency).map(classKey),
  );
  const options = (["BRL", "USD"] as const).flatMap((each) =>
    classOptions(each, custom).map((c) => ({ ...c, currency: each })),
  );
  const found = new Map(options.map((c) => [classKey(c), c]));
  return [...found.values()].filter((c) => held.has(classKey(c)));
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
