/**
 * A caixinha dos gráficos, uma só para todos: o título (a data ou o ativo), o valor
 * principal em destaque e poucas linhas de contexto.
 *
 * - Gráfico largo: fica ao lado do ponto, no lado que tem espaço, então não cobre o
 *   ponto, a legenda nem o título, e nunca passa da borda.
 * - Gráfico estreito (celular ou cartão pequeno): vira uma faixa fixa embaixo, sem dedo
 *   por cima. Sem nada escolhido, a faixa mostra o ponto mais recente, para a altura não
 *   mudar ao tocar.
 *
 * A figura precisa da classe `CHART_FIGURE` (a largura que conta é a do gráfico, não a da
 * tela). É só visual: quem usa leitor de tela ouve o rótulo do próprio gráfico.
 */
export const CHART_FIGURE = "@container flex flex-col gap-3";

export type TipRow = {
  name: string;
  value: string;
  /** Classe de cor da série (ex.: "bg-series-1") ou uma cor CSS. */
  colorClass?: string;
  color?: string;
  /** Traço fino em vez de quadrado (linha ou marca). */
  line?: boolean;
};

export type Tip = { title: string; rows: TipRow[] };

/** Partes que cabem numa caixinha sem virar tabela. */
const MAX_PARTS = 4;

/** Das partes de uma pilha, as maiores que existem no ponto, e quantas ficaram de fora. */
export function topParts<T extends { size: number }>(parts: T[]): { shown: T[]; rest: number } {
  const present = parts.filter((part) => part.size > 0);
  // Uma a mais no lugar de "e mais 1", que ocuparia a mesma linha.
  if (present.length <= MAX_PARTS + 1) return { shown: present, rest: 0 };
  const shown = [...present].sort((a, b) => b.size - a.size).slice(0, MAX_PARTS);
  return { shown, rest: present.length - MAX_PARTS };
}

/** Onde a caixa fica: ao lado de `x` (0 a 100), afastada `gap` (em %), no lado livre. */
export function tipSide(x: number, gap = 0): { left?: string; right?: string } {
  return x <= 50
    ? { left: `calc(${x + gap}% + 12px)` }
    : { right: `calc(${100 - x + gap}% + 12px)` };
}

/** A caixa ao lado do ponto. Vai dentro da área do desenho (`relative`). */
export function ChartTip({
  tip,
  x,
  gap,
  top = 0,
}: {
  tip: Tip;
  x: number;
  gap?: number;
  top?: number;
}) {
  return (
    <div
      aria-hidden="true"
      className="bg-surface text-ink border-line pointer-events-none absolute z-10 hidden w-max max-w-[min(18rem,calc(50%-1rem))] rounded-xl border px-3 py-2.5 shadow-lg @lg:block"
      style={{ ...tipSide(x, gap), top: `${top}%` }}
    >
      <TipBody tip={tip} />
    </div>
  );
}

/** A faixa embaixo do gráfico estreito. */
export function ChartTipStrip({ tip }: { tip: Tip }) {
  return (
    <div aria-hidden="true" className="border-line rounded-xl border px-3 py-2.5 @lg:hidden">
      <TipBody tip={tip} />
    </div>
  );
}

function TipBody({ tip }: { tip: Tip }) {
  return (
    <>
      <p className="text-muted text-xs">{tip.title}</p>
      {tip.rows.map((row, index) => (
        <p
          key={row.name}
          className={`mt-1 flex items-baseline justify-between gap-4 ${index === 0 ? "text-sm" : "text-xs"}`}
        >
          <span className="text-muted flex min-w-0 items-center gap-2">
            {(row.colorClass || row.color) && (
              <span
                className={`shrink-0 ${row.line ? "h-0.5 w-3 rounded-full" : "size-2 rounded-sm"} ${row.colorClass ?? ""}`}
                style={row.color ? { background: row.color } : undefined}
              />
            )}
            <span className="truncate">{row.name}</span>
          </span>
          <span
            className={`whitespace-nowrap tabular-nums ${index === 0 ? "font-semibold" : "font-medium"}`}
          >
            {row.value}
          </span>
        </p>
      ))}
    </>
  );
}
