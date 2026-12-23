import type { TrackLayout } from "@/lib/price-range";

const PIN = "absolute top-1/2 -translate-x-1/2 -translate-y-1/2";

/** Os marcadores da trilha: formas diferentes (não só cores) para valer também em preto e branco. */
function Dot() {
  return <span className="bg-brand ring-surface block size-3 rounded-full ring-2" />;
}
function Tick() {
  return <span className="bg-ink/70 block h-4 w-0.5 rounded-full" />;
}
function Diamond() {
  return <span className="border-ink bg-surface block size-2.5 rotate-45 border-2" />;
}
function Flag() {
  // Haste com cabeça quadrada: a média é só um traço, então o teto não se confunde com ela.
  return (
    <span className="bg-warn-ink relative block h-5 w-0.5">
      <span className="bg-warn-ink absolute -top-px left-1/2 block size-2 -translate-x-1/2" />
    </span>
  );
}

/**
 * Trilha de um ativo: a faixa da mínima à máxima do período, a média (traço), a cotação de
 * hoje (círculo), o preço médio PM (losango) e o preço teto (haste com cabeça quadrada). Só desenho: os
 * valores estão escritos na frase e na lista ao lado, então a trilha fica fora do leitor de
 * tela.
 */
export function PriceRangeTrack({ layout }: { layout: TrackLayout }) {
  const width = Math.max(layout.band.width, 1.5);
  return (
    <span aria-hidden="true" className="relative block h-6 w-full">
      <span className="bg-mist absolute inset-x-0 top-1/2 h-2 -translate-y-1/2 rounded-full" />
      <span
        className="bg-series-1/35 absolute top-1/2 h-2 -translate-y-1/2 rounded-full"
        style={{ left: `${layout.band.left}%`, width: `${width}%` }}
      />
      <span className={PIN} style={{ left: `${layout.average}%` }}>
        <Tick />
      </span>
      {layout.cost !== null && (
        <span className={PIN} style={{ left: `${layout.cost}%` }}>
          <Diamond />
        </span>
      )}
      {layout.ceiling !== null && (
        <span className={PIN} style={{ left: `${layout.ceiling}%` }}>
          <Flag />
        </span>
      )}
      <span className={PIN} style={{ left: `${layout.price}%` }}>
        <Dot />
      </span>
    </span>
  );
}

/** Legenda única do card (as mesmas formas da trilha). */
export function PriceRangeLegend() {
  return (
    <ul
      aria-label="Como ler a trilha de preço"
      className="text-muted flex flex-wrap gap-x-4 gap-y-1 text-xs"
    >
      <li className="flex items-center gap-1.5">
        <span aria-hidden="true" className="bg-series-1/35 block h-2 w-5 rounded-full" />
        mínima à máxima
      </li>
      <li className="flex items-center gap-1.5">
        <span aria-hidden="true">
          <Tick />
        </span>
        média do período
      </li>
      <li className="flex items-center gap-1.5">
        <span aria-hidden="true">
          <Dot />
        </span>
        cotação de hoje
      </li>
      <li className="flex items-center gap-1.5">
        <span aria-hidden="true">
          <Diamond />
        </span>
        preço médio (PM)
      </li>
      <li className="flex items-center gap-1.5">
        <span aria-hidden="true">
          <Flag />
        </span>
        preço teto
      </li>
    </ul>
  );
}
