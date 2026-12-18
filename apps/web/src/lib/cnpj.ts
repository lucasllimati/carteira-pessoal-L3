/**
 * CNPJ da empresa ou do fundo como a pessoa costuma ler: "11.222.333/0001-81". A API guarda
 * só as 14 posições (números ou, desde 2026, letras nas 12 primeiras) e confere os dígitos
 * verificadores; aqui é só exibição. Texto fora do formato volta como veio.
 */
export function formatCnpj(cnpj: string): string {
  if (!/^[0-9A-Z]{12}[0-9]{2}$/.test(cnpj)) return cnpj;
  return `${cnpj.slice(0, 2)}.${cnpj.slice(2, 5)}.${cnpj.slice(5, 8)}/${cnpj.slice(8, 12)}-${cnpj.slice(12)}`;
}
