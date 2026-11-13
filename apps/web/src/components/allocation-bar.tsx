"use client";

import { useState } from "react";

import type { Position } from "@/lib/api";
import { formatMoney, formatPercent } from "@/lib/format";

/**
 * Alocação por ativo numa moeda: barra horizontal segmentada + legenda com valores.
 * Paleta categórica validada (skill dataviz) em ordem fixa por peso; a partir do 8º
 * ativo, o restante vira "Outros". Identidade nunca só por cor: a legenda lista
 * ticker, % e valor, e cada segmento tem tooltip e rótulo acessível.
 */
const MAX_SEGMENTS = 7;
const SERIES = Array.from({ length: 8 }, (_, i) => `var(--series-${i + 1})`);

type Segment = { key: string; label: string; weight: number; weightText: string; value: string };

function buildSegments(positions: Position[]): Segment[] {
  const sorted = [...positions].sort((a, b) => Number(b.weight_pct) - Number(a.weight_pct));
  const main = sorted.slice(0, MAX_SEGMENTS).map((p) => ({
    key: p.ticker,
    label: p.ticker,
    weight: Number(p.weight_pct),
    weightText: p.weight_pct,
    value: p.market_value ?? p.total_cost,
  }));
  const rest = sorted.slice(MAX_SEGMENTS);
  if (rest.length === 0) return main;
  // "Outros": soma só para desenhar a barra; os valores exatos ficam na tabela.
  const restWeight = rest.reduce((sum, p) => sum + Number(p.weight_pct), 0);
  return [
    ...main,
    {
      key: "__outros",
      label: `Outros (${rest.length})`,
      weight: restWeight,
      weightText: restWeight.toFixed(2),
      value: "",
    },
  ];
}

export function AllocationBar({
  positions,
  currency,
  hidden,
}: {
  positions: Position[];
  currency: "BRL" | "USD";
  hidden: boolean;
}) {
  const [active, setActive] = useState<string | null>(null);
  const segments = buildSegments(positions);
  if (segments.length === 0) return null;

  return (
    <figure className="flex flex-col gap-4">
      <div
        role="img"
        aria-label={`Alocação: ${segments.map((s) => `${s.label} ${formatPercent(s.weightText).replace("+", "")}`).join(", ")}`}
        className="bg-mist flex h-4 w-full gap-[2px] overflow-hidden rounded-full"
      >
        {segments.map((segment, index) => (
          <div
            key={segment.key}
            title={`${segment.label}: ${formatPercent(segment.weightText).replace("+", "")}`}
            onMouseEnter={() => setActive(segment.key)}
            onMouseLeave={() => setActive(null)}
            className="h-full transition-opacity"
            style={{
              width: `${Math.max(segment.weight, 0.5)}%`,
              background: SERIES[index],
              opacity: active && active !== segment.key ? 0.35 : 1,
            }}
          />
        ))}
      </div>
      <figcaption>
        <ul className="grid gap-x-6 gap-y-2 text-sm sm:grid-cols-2 lg:grid-cols-3">
          {segments.map((segment, index) => (
            <li
              key={segment.key}
              onMouseEnter={() => setActive(segment.key)}
              onMouseLeave={() => setActive(null)}
              className={`flex items-center gap-2 rounded-md px-1 ${active === segment.key ? "bg-mist" : ""}`}
            >
              <span
                aria-hidden="true"
                className="size-2.5 shrink-0 rounded-sm"
                style={{ background: SERIES[index] }}
              />
              <span className="font-medium">{segment.label}</span>
              <span className="text-muted ml-auto tabular-nums">
                {formatPercent(segment.weightText).replace("+", "")}
              </span>
              {segment.value && (
                <span className="w-28 text-right tabular-nums">
                  {formatMoney(segment.value, currency, hidden)}
                </span>
              )}
            </li>
          ))}
        </ul>
      </figcaption>
    </figure>
  );
}
