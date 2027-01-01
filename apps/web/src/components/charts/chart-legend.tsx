"use client";

import { useState } from "react";

export type LegendItem = {
  key: string;
  name: string;
  /** O desenho da série (quadrado, traço ou bolinha), na cor dela. */
  mark: React.ReactNode;
};

/** O que está à vista depois de um toque; esconder a última traz todas de volta. */
export function nextOff(
  keys: readonly string[],
  off: ReadonlySet<string>,
  key: string,
): ReadonlySet<string> {
  const next = new Set(off);
  if (!next.delete(key)) next.add(key);
  return keys.every((each) => next.has(each)) ? new Set() : next;
}

/** Quais séries do gráfico estão à vista. A escolha vale enquanto a tela está aberta. */
export function useLegend(keys: readonly string[]) {
  const [off, setOff] = useState<ReadonlySet<string>>(new Set());
  // Outro filtro pode trazer só séries que estavam escondidas: o gráfico nunca fica vazio.
  const ignored = keys.every((key) => off.has(key));
  return {
    isOn: (key: string) => ignored || !off.has(key),
    toggle: (key: string) => setOff(nextOff(keys, ignored ? new Set() : off, key)),
  };
}

/** A legenda de todo gráfico: com duas séries ou mais, tocar num nome esconde ou mostra. */
export function ChartLegend({
  items,
  legend,
}: {
  items: LegendItem[];
  legend: ReturnType<typeof useLegend>;
}) {
  return (
    <ul className="text-muted flex flex-wrap gap-x-4 gap-y-1 text-xs">
      {items.map(({ key, name, mark }) => {
        const on = legend.isOn(key);
        return (
          <li key={key} className="flex items-center">
            {items.length < 2 ? (
              <span className="flex items-center gap-2">
                {mark}
                {name}
              </span>
            ) : (
              <button
                type="button"
                aria-pressed={on}
                title={on ? "Esconder no gráfico" : "Mostrar no gráfico"}
                onClick={() => legend.toggle(key)}
                className={`hover:text-ink focus-visible:outline-brand flex min-h-6 items-center gap-2 rounded-sm text-left focus-visible:outline-2 ${
                  on ? "" : "line-through opacity-60"
                }`}
              >
                <span aria-hidden="true" className={`flex ${on ? "" : "opacity-40"}`}>
                  {mark}
                </span>
                {name}
              </button>
            )}
          </li>
        );
      })}
    </ul>
  );
}
