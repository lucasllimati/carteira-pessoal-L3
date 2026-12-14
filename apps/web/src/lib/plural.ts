/**
 * Plurais dos textos da tela (revisão 2026-12-14, glossário de UI): nunca "lançamento(s)".
 * Em português o zero vai no plural ("0 lançamentos"); o singular é só para 1.
 */

/** A forma certa para a quantidade: verbos e adjetivos que concordam com o número. */
export function pick(n: number, singular: string, plural: string): string {
  return n === 1 ? singular : plural;
}

/** O número com a palavra: "1 lançamento", "3 lançamentos" (plural padrão: + "s"). */
export function count(n: number, singular: string, plural = `${singular}s`): string {
  return `${n} ${pick(n, singular, plural)}`;
}
