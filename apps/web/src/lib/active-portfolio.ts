/**
 * Carteira ativa (ADR 0009), **por aba**: cada aba guarda em memória a carteira que está
 * mostrando, e é ela que vai no header de todo pedido. Assim uma aba nunca grava na
 * carteira escolhida em outra (trocar numa aba não muda as outras).
 *
 * O `localStorage` guarda só a última escolha, como ponto de partida para uma aba nova ou
 * recarregada (`loadActivePortfolio`): só o id, preferência de interface, nada sensível.
 * `null` = a principal, que é o padrão da API sem o header.
 *
 * O servidor confere o id em todo pedido: inválido, apagado ou de outra pessoa volta 404
 * com `code: "portfolio_not_found"` e o cliente cai para a principal (`lib/api.ts`).
 */

export const ACTIVE_PORTFOLIO_KEY = "carteira:active-portfolio";
export const PORTFOLIO_HEADER = "X-Carteira-Portfolio";
/** Código do 404 da carteira ativa (os 404 das rotas `/portfolios/{id}` não têm). */
export const PORTFOLIO_NOT_FOUND_CODE = "portfolio_not_found";
/** Evento disparado quando a carteira ativa sumiu e a aba voltou para a principal. */
export const PORTFOLIO_RESET_EVENT = "carteira:portfolio-reset";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

// A carteira desta aba (módulo = uma instância por aba).
let tabPortfolio: string | null = null;

/** Lê a última escolha guardada e a adota nesta aba (ao abrir ou recarregar o app). */
export function loadActivePortfolio(): string | null {
  let stored: string | null = null;
  try {
    stored = globalThis.localStorage?.getItem(ACTIVE_PORTFOLIO_KEY) ?? null;
  } catch {
    stored = null; // armazenamento bloqueado: vale a principal
  }
  tabPortfolio = stored !== null && UUID.test(stored) ? stored : null;
  return tabPortfolio;
}

/** A carteira que esta aba está mostrando (`null` = a principal). */
export function getActivePortfolio(): string | null {
  return tabPortfolio;
}

/** Troca a carteira desta aba e lembra a escolha para as próximas abas. */
export function setActivePortfolio(id: string | null): void {
  tabPortfolio = id;
  try {
    if (id === null) globalThis.localStorage?.removeItem(ACTIVE_PORTFOLIO_KEY);
    else globalThis.localStorage?.setItem(ACTIVE_PORTFOLIO_KEY, id);
  } catch {
    // armazenamento bloqueado: vale nesta aba, só não é lembrada
  }
}

/** A carteira ativa não existe mais: volta para a principal e avisa o app. */
export function resetActivePortfolio(): void {
  setActivePortfolio(null);
  if (typeof window !== "undefined") window.dispatchEvent(new Event(PORTFOLIO_RESET_EVENT));
}
