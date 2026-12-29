import type { Destination } from "./go-to";

/**
 * Item de menu ativo para a rota atual. Compara por segmento inteiro: `/carteiras` não
 * acende `/carteira` (Posições), mas `/carteira/ITSA4` acende.
 */
export function isActive(pathname: string, href: string): boolean {
  if (href === "/") return pathname === "/";
  return pathname === href || pathname.startsWith(`${href}/`);
}

/** Item do menu que também cobre telas "filhas" (ex.: Posições acende em `/metas`). */
export type MenuEntry = { href: string; also?: readonly string[] };

/** O item fica aceso na própria rota e nas rotas filhas que ele agrupa. */
export function isEntryActive(pathname: string, entry: MenuEntry): boolean {
  return [entry.href, ...(entry.also ?? [])].some((href) => isActive(pathname, href));
}

/** A tela atual entre as conhecidas: vence o endereço mais específico (o mais longo). */
export function currentDestination<T extends Destination>(
  pathname: string,
  destinations: readonly T[],
): T | undefined {
  let best: T | undefined;
  for (const item of destinations) {
    if (isActive(pathname, item.href) && (!best || item.href.length > best.href.length)) {
      best = item;
    }
  }
  return best;
}

/**
 * As abas da seção em que a pessoa está, só na tela exata de uma das abas: o detalhe de
 * um ativo (`/carteira/ITSA4`) não repete as abas de Posições.
 */
export function sectionTabs<T extends Destination>(
  pathname: string,
  sections: readonly (readonly T[])[],
): readonly T[] | undefined {
  return sections.find((tabs) => tabs.some((tab) => tab.href === pathname));
}

/** No modo Essencial, saem as abas de análise fina; a que está aberta fica. */
export function essentialTabs<T extends Destination>(
  tabs: readonly T[],
  pathname: string,
  advanced: ReadonlySet<string>,
): readonly T[] {
  return tabs.filter((tab) => tab.href === pathname || !advanced.has(tab.href));
}
