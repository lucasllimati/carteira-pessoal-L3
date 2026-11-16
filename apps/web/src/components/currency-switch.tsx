"use client";

import type { CurrencyCode } from "@/lib/format";

const LABEL: Record<CurrencyCode, string> = { BRL: "Reais", USD: "Dólares" };

/** Chave entre as moedas da carteira (cada moeda é um patrimônio separado, sem conversão). */
export function CurrencySwitch({
  options,
  value,
  onChange,
}: {
  options: CurrencyCode[];
  value: CurrencyCode;
  onChange: (currency: CurrencyCode) => void;
}) {
  if (options.length < 2) return null;
  return (
    <div
      role="group"
      aria-label="Moeda"
      className="bg-panel-line/60 inline-flex shrink-0 rounded-full p-1 text-sm font-medium"
    >
      {options.map((option) => {
        const selected = option === value;
        return (
          <button
            key={option}
            type="button"
            aria-pressed={selected}
            onClick={() => onChange(option)}
            className={`focus-visible:outline-accent rounded-full px-3.5 py-1.5 focus-visible:outline-2 focus-visible:outline-offset-2 ${
              selected ? "bg-accent text-on-accent" : "text-on-panel-muted hover:text-on-panel"
            }`}
          >
            {LABEL[option]}
          </button>
        );
      })}
    </div>
  );
}
