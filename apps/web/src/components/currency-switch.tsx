"use client";

import type { CurrencyCode } from "@/lib/format";

const LABEL: Record<CurrencyCode, string> = { BRL: "Reais", USD: "Dólares" };

const TONES = {
  // Sobre o painel verde do patrimônio.
  panel: {
    track: "bg-panel-line/60",
    idle: "text-on-panel-muted hover:text-on-panel",
    focus: "focus-visible:outline-accent",
  },
  // Sobre cartões claros (gráficos e listas).
  surface: {
    track: "bg-mist",
    idle: "text-muted hover:text-ink",
    focus: "focus-visible:outline-brand",
  },
} as const;

/** Chave entre as moedas da carteira (cada moeda é um patrimônio separado, sem conversão). */
export function CurrencySwitch({
  options,
  value,
  onChange,
  tone = "panel",
}: {
  options: CurrencyCode[];
  value: CurrencyCode;
  onChange: (currency: CurrencyCode) => void;
  tone?: keyof typeof TONES;
}) {
  if (options.length < 2) return null;
  const style = TONES[tone];
  return (
    <div
      role="group"
      aria-label="Moeda"
      className={`${style.track} inline-flex shrink-0 rounded-full p-1 text-sm font-medium`}
    >
      {options.map((option) => {
        const selected = option === value;
        return (
          <button
            key={option}
            type="button"
            aria-pressed={selected}
            onClick={() => onChange(option)}
            className={`${style.focus} rounded-full px-3.5 py-1.5 focus-visible:outline-2 focus-visible:outline-offset-2 ${
              selected ? "bg-accent text-on-accent" : style.idle
            }`}
          >
            {LABEL[option]}
          </button>
        );
      })}
    </div>
  );
}
