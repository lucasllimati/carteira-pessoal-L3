/**
 * Item de menu ativo para a rota atual. Compara por segmento inteiro: `/carteiras` não
 * acende `/carteira` (Posições), mas `/carteira/ITSA4` acende.
 */
export function isActive(pathname: string, href: string): boolean {
  if (href === "/") return pathname === "/";
  return pathname === href || pathname.startsWith(`${href}/`);
}
