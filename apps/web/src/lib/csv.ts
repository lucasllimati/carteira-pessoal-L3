/**
 * Célula de um CSV que vai abrir no Excel: a que começaria como fórmula sai com um
 * apóstrofo na frente (o Excel mostra o texto, não executa) e com aspas se precisa.
 */
export const FORMULA = /^[=+\-@＝＋－＠\t]/;

export function csvCell(raw: string): string {
  const value = FORMULA.test(raw) ? `'${raw}` : raw;
  return /[;"\r\n]/.test(value) ? `"${value.replace(/"/g, '""')}"` : value;
}
