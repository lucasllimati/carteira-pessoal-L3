import { formatPercent } from "@/lib/format";
import { sparkPoints } from "@/lib/price-trend";

/**
 * Linha pequena do preço, sem eixo: mostra só o caminho. O número da variação fica escrito
 * ao lado por quem usa, então a cor nunca informa sozinha. Com menos de dois pontos, nada.
 */
export function Sparkline({
  points,
  change,
  label,
  width = 88,
  height = 28,
}: {
  points: readonly { close: string }[];
  /** Variação do período ("-3.10"), que dá o tom da linha; `null` = neutro. */
  change: string | null;
  /** "ITSA4 em 30 dias" */
  label: string;
  width?: number;
  height?: number;
}) {
  const line = sparkPoints(points, width, height);
  if (line === null) return null;
  const tone = change === null ? "text-muted" : change.startsWith("-") ? "text-loss" : "text-gain";
  return (
    <svg
      role="img"
      aria-label={`${label}${change === null ? "" : `: ${formatPercent(change)}`}`}
      viewBox={`0 0 ${width} ${height}`}
      width={width}
      height={height}
      className={`${tone} max-w-full shrink-0`}
    >
      <polyline
        points={line}
        fill="none"
        stroke="currentColor"
        strokeWidth={2}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}
