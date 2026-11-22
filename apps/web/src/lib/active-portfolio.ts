/**
 * Carteira ativa (ADR 0009): só o id fica no navegador, como preferência de interface
 * (nada sensível). `null` = a principal, que é o padrão da API sem o header.
 *
 * O servidor confere o id em todo pedido: um id inválido, apagado ou de outra pessoa
 * volta 404 e o cliente cai para a principal (`lib/api.ts`).
 */

export const ACTIVE_PORTFOLIO_KEY = "carteira:active-portfolio";
export const PORTFOLIO_HEADER = "X-Carteira-Portfolio";
/** Evento disparado quando a carteira ativa sumiu e o app voltou para a principal. */
export const PORTFOLIO_RESET_EVENT = "carteira:portfolio-reset";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export function getActivePortfolio(): string | null {
  try {
    const stored = globalThis.localStorage?.getItem(ACTIVE_PORTFOLIO_KEY) ?? null;
    return stored !== null && UUID.test(stored) ? stored : null;
  } catch {
    return null; // armazenamento bloqueado: vale a principal
  }
}

export function setActivePortfolio(id: string | null): void {
  try {
    if (id === null) globalThis.localStorage?.removeItem(ACTIVE_PORTFOLIO_KEY);
    else globalThis.localStorage?.setItem(ACTIVE_PORTFOLIO_KEY, id);
  } catch {
    // armazenamento bloqueado: a escolha só não é lembrada
  }
}

/** A carteira ativa não existe mais: volta para a principal e avisa o app. */
export function resetActivePortfolio(): void {
  setActivePortfolio(null);
  if (typeof window !== "undefined") window.dispatchEvent(new Event(PORTFOLIO_RESET_EVENT));
}
