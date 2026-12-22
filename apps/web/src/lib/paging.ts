/**
 * Paginação no navegador ("Mostrar mais") de listas que já chegaram inteiras da API.
 *
 * O limite pertence a um "escopo" (mês, conta, categoria, busca…): ao mudar o escopo a lista
 * volta a mostrar só a primeira página, sem efeito de reinício (o escopo antigo é ignorado).
 */
export const PAGE_SIZE = 50;

export type Paging = { scope: string; limit: number };

/** Estado inicial: a primeira página do escopo dado. */
export function firstPage(scope: string, page: number = PAGE_SIZE): Paging {
  return { scope, limit: page };
}

/** Quantos itens mostrar agora; um escopo diferente do guardado volta à primeira página. */
export function limitFor(paging: Paging, scope: string, page: number = PAGE_SIZE): number {
  return paging.scope === scope ? paging.limit : page;
}

/** Mais uma página no escopo atual (se o escopo mudou, parte da primeira página). */
export function showMore(paging: Paging, scope: string, page: number = PAGE_SIZE): Paging {
  return { scope, limit: limitFor(paging, scope, page) + page };
}

/** Quantos itens ainda estão escondidos (nunca negativo). */
export function remaining(total: number, limit: number): number {
  return Math.max(0, total - limit);
}
