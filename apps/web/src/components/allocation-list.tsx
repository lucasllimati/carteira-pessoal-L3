import type { Position } from "@/lib/api";
import type { CurrencyCode } from "@/lib/format";
import { formatMoney, formatPercent } from "@/lib/format";

/**
 * Onde está o dinheiro: barras horizontais ranqueadas, uma por ativo, numa cor só
 * (skill dataviz: comparar partes de um todo → barras numa linha de base comum).
 * Cada linha já mostra nome, % e valor, então a cor não identifica nada sozinha.
 * Do 8º ativo em diante, tudo vira "Outros"; a lista completa fica em Posições.
 */
const MAX_ROWS = 7;

export type Row = {
  key: string;
  label: string;
  weight: number;
  weightText: string;
  value: string | null;
};

export function buildRows(positions: Position[]): Row[] {
  const sorted = [...positions].sort((a, b) => Number(b.weight_pct) - Number(a.weight_pct));
  const rows: Row[] = sorted.slice(0, MAX_ROWS).map((p) => ({
    key: p.ticker,
    label: p.ticker,
    weight: Number(p.weight_pct),
    weightText: p.weight_pct,
    value: p.market_value ?? p.total_cost,
  }));
  const rest = sorted.slice(MAX_ROWS);
  if (rest.length > 0) {
    // Soma só para o comprimento da barra e o %; valores exatos ficam em Posições.
    const restWeight = rest.reduce((sum, p) => sum + Number(p.weight_pct), 0);
    rows.push({
      key: "__outros",
      label: `${rest.length} outros`,
      weight: restWeight,
      weightText: restWeight.toFixed(2),
      value: null,
    });
  }
  return rows;
}

const percent = (value: string) => formatPercent(value).replace("+", "");

export function AllocationList({
  positions,
  currency,
  hidden,
}: {
  positions: Position[];
  currency: CurrencyCode;
  hidden: boolean;
}) {
  const rows = buildRows(positions);
  if (rows.length === 0) return null;
  // A maior barra ocupa a largura toda: as diferenças entre os ativos ficam legíveis.
  const max = Math.max(...rows.filter((row) => row.value !== null).map((row) => row.weight), 1);

  return (
    <ol className="@container flex flex-col gap-3.5">
      {rows.map((row) => (
        <li
          key={row.key}
          className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-1.5 @md:grid-cols-[5.5rem_minmax(0,1fr)_3.75rem_7.5rem]"
        >
          <span className="truncate text-sm font-semibold">{row.label}</span>
          <span className="text-right text-sm tabular-nums @md:order-last">
            {row.value === null ? "" : formatMoney(row.value, currency, hidden)}
          </span>
          {row.value === null ? (
            <span className="text-muted text-sm">ativos menores, somados</span>
          ) : (
            <span aria-hidden="true" className="bg-mist h-2 overflow-hidden rounded-full">
              <span
                className="bg-chart block h-full rounded-full"
                style={{ width: `${Math.max((row.weight / max) * 100, 1.5)}%` }}
              />
            </span>
          )}
          <span className="text-muted text-right text-sm tabular-nums">
            {percent(row.weightText)}
          </span>
        </li>
      ))}
    </ol>
  );
}
