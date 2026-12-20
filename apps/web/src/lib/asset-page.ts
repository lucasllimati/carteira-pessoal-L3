/** Código do ativo lido da URL da tela do ativo (`/ativo?codigo=`). */

const CODE = /^[A-Z0-9][A-Z0-9.-]{0,11}$/; // como a API: começa com letra ou número

/** Maiúsculo e sem espaços; `null` quando falta ou não parece um código (a tela explica). */
export function readAssetCode(value: string | null): string | null {
  const code = (value ?? "").trim().toUpperCase();
  return CODE.test(code) ? code : null;
}
