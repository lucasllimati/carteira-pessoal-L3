/**
 * Eixo de dinheiro de um gráfico de linha. Quando os valores ficam longe do zero (todos acima
 * de metade do maior), a escala começa perto do menor: sem isso as linhas ficam espremidas no
 * topo. Marcas em passos redondos (1, 2, 2,5 ou 5 × 10ⁿ). Só para desenhar: nada de dinheiro
 * é calculado aqui.
 */
export type MoneyScale = { low: number; high: number; ticks: number[]; fromZero: boolean };

const STEPS = [1, 2, 2.5, 5, 10];
/** Intervalos entre as marcas, no máximo. */
const INTERVALS = 5;
/** Variação mínima do eixo: 2% do maior valor (série quase parada não vira montanha). */
const MIN_SPAN = 0.02;

function niceStep(span: number): number {
  const raw = span / INTERVALS;
  const power = 10 ** Math.floor(Math.log10(raw));
  return (STEPS.find((step) => step * power >= raw * (1 - 1e-9)) ?? 10) * power;
}

export function moneyScale(values: number[]): MoneyScale {
  const max = Math.max(...values, 0);
  if (max <= 0) return { low: 0, high: 1, ticks: [0, 1], fromZero: true };
  const min = Math.max(Math.min(...values), 0);
  const fromZero = min < max / 2;
  const middle = (min + max) / 2;
  const half = Math.max(max - min, max * MIN_SPAN) / 2;
  const bottom = fromZero ? 0 : middle - half;
  const top = fromZero ? max : middle + half;
  const step = niceStep(top - bottom);
  const first = Math.floor(bottom / step + 1e-9);
  const last = Math.ceil(top / step - 1e-9);
  const ticks = Array.from({ length: last - first + 1 }, (_, i) => (first + i) * step);
  return { low: ticks[0], high: ticks[ticks.length - 1], ticks, fromZero: ticks[0] === 0 };
}
