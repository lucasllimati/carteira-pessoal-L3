"use client";

import { useId, useState, useSyncExternalStore } from "react";

import {
  currentTheme,
  nextTheme,
  setTheme,
  subscribeTheme,
  themeLabel,
  THEMES,
  type ThemeId,
} from "@/lib/theme";

/** O tema em uso (memória do módulo), atualizado nesta aba e nas outras. No servidor e
 * na hidratação vale "auto"; o `<html>` já foi pintado pelo script do `<head>`. */
export function useTheme(): ThemeId {
  return useSyncExternalStore(subscribeTheme, currentTheme, () => "auto");
}

/**
 * Miniatura desenhada com os tokens do próprio tema (`data-theme` no elemento): fundo,
 * painel, cartão com barras de dado e o botão da marca. O automático mostra os dois Mata.
 */
function Swatch({ id }: { id: ThemeId }) {
  if (id === "auto") {
    return (
      <span aria-hidden="true" className="flex h-14 overflow-hidden rounded-lg">
        <span className="flex-1">
          <Mini id="mata-claro" />
        </span>
        <span className="flex-1">
          <Mini id="mata-escuro" />
        </span>
      </span>
    );
  }
  return (
    <span aria-hidden="true" className="block h-14 overflow-hidden rounded-lg">
      <Mini id={id} />
    </span>
  );
}

function Mini({ id }: { id: Exclude<ThemeId, "auto"> }) {
  return (
    <span data-theme={id} className="bg-bg flex h-full items-end gap-1.5 p-2">
      <span className="bg-panel h-full w-3 rounded-sm" />
      <span className="bg-surface border-line flex h-full flex-1 items-end gap-1 rounded-sm border p-1">
        <span className="bg-chart h-1/2 w-1.5 rounded-t-sm" />
        <span className="bg-chart h-full w-1.5 rounded-t-sm" />
        <span className="bg-series-2 h-2/3 w-1.5 rounded-t-sm" />
        <span className="bg-brand ml-auto h-2 w-4 rounded-full" />
      </span>
    </span>
  );
}

/**
 * Cartão "Aparência" (Conta): rádios nativos num `fieldset` nomeado pelo título (setas
 * do teclado e um só ponto de Tab, como manda o padrão de rádio), troca na hora.
 */
export function ThemePicker() {
  const theme = useTheme();
  const name = useId();
  const titleId = useId();
  const hintId = useId();
  return (
    <section
      aria-labelledby={titleId}
      className="bg-surface flex min-w-0 flex-col gap-3 rounded-2xl p-5"
    >
      <div>
        <h2 id={titleId} className="text-lg font-semibold">
          Aparência
        </h2>
        <p id={hintId} className="text-muted text-sm">
          Troca na hora e fica lembrada neste navegador. Nos temas Branco e Preto, só os dados
          (gráficos, ganho e perda) têm cor.
        </p>
      </div>
      <fieldset
        aria-labelledby={titleId}
        aria-describedby={hintId}
        className="m-0 grid min-w-0 grid-cols-2 gap-3 border-0 p-0 sm:grid-cols-3"
      >
        {THEMES.map((option) => (
          <label
            key={option.id}
            className="border-line hover:border-muted has-checked:border-brand has-checked:ring-brand has-focus-visible:outline-brand flex cursor-pointer flex-col gap-2 rounded-xl border p-2 has-checked:ring-1 has-focus-visible:outline-2 has-focus-visible:outline-offset-2"
          >
            <input
              type="radio"
              name={name}
              value={option.id}
              checked={option.id === theme}
              onChange={() => setTheme(option.id)}
              className="sr-only"
            />
            <Swatch id={option.id} />
            <span className="px-1">
              <span className="block text-sm font-medium">{option.label}</span>
              <span className="text-muted block text-xs">{option.hint}</span>
            </span>
          </label>
        ))}
      </fieldset>
    </section>
  );
}

/** Atalho da barra lateral e de Mais: percorre os temas para comparar sem sair da tela.
 * O nome é o texto visível; o tema aplicado é anunciado numa região viva. */
export function ThemeCycleButton({ className = "" }: { className?: string }) {
  const theme = useTheme();
  const [announced, setAnnounced] = useState("");
  const change = () => {
    const next = nextTheme(theme);
    setTheme(next);
    setAnnounced(`Tema aplicado: ${themeLabel(next)}.`);
  };
  return (
    <>
      <button
        type="button"
        onClick={change}
        className={`text-muted hover:text-ink focus-visible:outline-brand flex items-center gap-3 rounded-xl px-3 py-2 text-left text-sm font-medium focus-visible:outline-2 ${className}`}
      >
        <span
          aria-hidden="true"
          className="border-line block size-[18px] shrink-0 overflow-hidden rounded-full border"
        >
          <span className="bg-brand block h-full w-1/2" />
        </span>
        <span>
          Tema: {themeLabel(theme)}
          <span className="sr-only"> (trocar para {themeLabel(nextTheme(theme))})</span>
        </span>
      </button>
      <span role="status" className="sr-only">
        {announced}
      </span>
    </>
  );
}
