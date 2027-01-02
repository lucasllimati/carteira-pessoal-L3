/**
 * Mapa de blocos (treemap) "squarified" (Bruls, Huizing e van Wijk, 2000): cada item
 * ganha um retângulo de área proporcional ao valor, o mais quadrado possível. Puro e só
 * para desenhar (`number`); os valores em texto vêm de quem chama.
 */
import { formatPercent, toChartNumber } from "./format";

export type TreemapItem = { key: string; value: number };
export type Box = { x: number; y: number; w: number; h: number };
export type TreemapRect = Box & { key: string };

function worst(row: number[], side: number): number {
  const sum = row.reduce((a, b) => a + b, 0);
  const max = Math.max(...row);
  const min = Math.min(...row);
  const s2 = side * side;
  return Math.max((s2 * max) / (sum * sum), (sum * sum) / (s2 * min));
}

export function squarify(items: TreemapItem[], box: Box): TreemapRect[] {
  const positive = items.filter((i) => i.value > 0).sort((a, b) => b.value - a.value);
  const total = positive.reduce((sum, i) => sum + i.value, 0);
  if (total <= 0 || box.w <= 0 || box.h <= 0) return [];
  const scale = (box.w * box.h) / total;
  const areas = positive.map((i) => ({ key: i.key, area: i.value * scale }));
  const rects: TreemapRect[] = [];
  let free = { ...box };
  let row: { key: string; area: number }[] = [];

  const layout = (current: { key: string; area: number }[]) => {
    const sum = current.reduce((a, r) => a + r.area, 0);
    if (free.w >= free.h) {
      // Coluna à esquerda, de cima para baixo.
      const width = sum / free.h;
      let y = free.y;
      for (const r of current) {
        const h = r.area / width;
        rects.push({ key: r.key, x: free.x, y, w: width, h });
        y += h;
      }
      free = { x: free.x + width, y: free.y, w: free.w - width, h: free.h };
    } else {
      // Linha em cima, da esquerda para a direita.
      const height = sum / free.w;
      let x = free.x;
      for (const r of current) {
        const w = r.area / height;
        rects.push({ key: r.key, x, y: free.y, w, h: height });
        x += w;
      }
      free = { x: free.x, y: free.y + height, w: free.w, h: free.h - height };
    }
  };

  for (const item of areas) {
    const side = Math.min(free.w, free.h);
    const next = [...row, item];
    if (
      row.length === 0 ||
      worst(
        next.map((r) => r.area),
        side,
      ) <=
        worst(
          row.map((r) => r.area),
          side,
        )
    ) {
      row = next;
    } else {
      layout(row);
      row = [item];
    }
  }
  if (row.length > 0) layout(row);
  return rects;
}

/** Até quantos % a cor fica mais forte. */
const FULL_DAY = 3;

/** O texto e a cor de um ativo no mapa do dia: o sinal vem escrito, a cor só reforça. */
export function dayTint(change: string | null): { text: string; color: string } {
  const value = change === null ? 0 : toChartNumber(change);
  const strength = Math.round(12 + 38 * Math.min(Math.abs(value) / FULL_DAY, 1));
  return {
    text: change === null ? "sem cotação" : formatPercent(change),
    color:
      value === 0
        ? "var(--mist)"
        : `color-mix(in oklab, var(--${value > 0 ? "gain" : "loss"}) ${strength}%, var(--surface))`,
  };
}
