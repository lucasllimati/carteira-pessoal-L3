/** Dias corridos entre duas datas ISO ("2026-12-26"), sem fuso; negativo se `to` já passou. */
export const daysBetween = (from: string, to: string): number =>
  Math.round((Date.parse(`${to}T00:00:00Z`) - Date.parse(`${from}T00:00:00Z`)) / 86_400_000);
