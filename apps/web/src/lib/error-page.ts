/**
 * Página de erro (`app/error.tsx` e `app/global-error.tsx`): o que dá para mostrar sem
 * vazar nada. A mensagem do erro nunca vai para a tela; só a referência (`digest`) que o
 * Next gera para os erros do servidor, útil para quem cuida do computador achar a linha
 * do log.
 */

const MAX_LENGTH = 32;
const SAFE = /^[A-Za-z0-9_-]+$/;

/** A referência do erro, se o Next mandou uma e ela é curta e sem símbolos; senão `null`. */
export function errorReference(error: unknown): string | null {
  if (typeof error !== "object" || error === null || !("digest" in error)) return null;
  const digest = (error as { digest?: unknown }).digest;
  if (typeof digest !== "string" || digest.length === 0 || digest.length > MAX_LENGTH) return null;
  return SAFE.test(digest) ? digest : null;
}
