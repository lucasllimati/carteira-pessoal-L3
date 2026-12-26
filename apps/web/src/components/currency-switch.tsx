"use client";

import type { CurrencyCode } from "@/lib/format";

import type { MoneyChoice, MoneyView } from "./use-money-view";

const LABEL: Record<MoneyChoice, string> = { ALL: "Tudo", BRL: "Reais", USD: "Dólares" };

const TONES = {
  // Sobre o painel verde do patrimônio.
  panel: {
    track: "bg-panel-line/60",
    idle: "text-on-panel-muted hover:text-on-panel",
    focus: "focus-visible:outline-accent",
    note: "text-on-panel-muted",
  },
  // Sobre cartões claros (gráficos e listas).
  surface: {
    track: "bg-mist",
    idle: "text-muted hover:text-ink",
    focus: "focus-visible:outline-brand",
    note: "text-muted",
  },
} as const;
type Tone = keyof typeof TONES;

/**
 * O filtro de moeda das telas: "Tudo" (o padrão), Reais ou Dólares, com a cotação usada logo
 * abaixo. Some quando só há uma moeda. `align="end"` só onde ele encosta na direita da tela:
 * na esquerda, o botão e a cotação começam juntos.
 */
export function MoneyFilter({
  view,
  tone = "surface",
  align = "start",
}: {
  view: MoneyView;
  tone?: Tone;
  align?: "start" | "end";
}) {
  if (view.options.length < 2) return null;
  return (
    <div className={`flex flex-col items-start gap-1 ${align === "end" ? "sm:items-end" : ""}`}>
      <CurrencySwitch
        options={view.options}
        value={view.value}
        onChange={view.choose}
        tone={tone}
      />
      {view.note && <p className={`${TONES[tone].note} text-xs`}>{view.note}</p>}
    </div>
  );
}

/** Chave entre moedas; para o filtro de uma tela, com "Tudo", use `MoneyFilter`. */
export function CurrencySwitch<T extends MoneyChoice = CurrencyCode>({
  options,
  value,
  onChange,
  tone = "panel",
}: {
  options: T[];
  value: T;
  onChange: (choice: T) => void;
  tone?: Tone;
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
