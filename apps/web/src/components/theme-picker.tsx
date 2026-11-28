"use client";

import { useEffect, useState } from "react";

import {
  applyTheme,
  nextTheme,
  readTheme,
  setTheme,
  THEME_EVENT,
  THEME_KEY,
  THEMES,
  type ThemeId,
} from "@/lib/theme";

/** O tema em uso, atualizado quando muda nesta aba ou em outra. */
export function useTheme(): ThemeId {
  const [theme, setCurrent] = useState<ThemeId>("auto");
  useEffect(() => {
    const sync = () => setCurrent(readTheme());
    const fromOtherTab = (event: StorageEvent) => {
      if (event.key !== THEME_KEY) return;
      const id = readTheme();
      applyTheme(id, document.documentElement);
      setCurrent(id);
    };
    sync();
    window.addEventListener(THEME_EVENT, sync);
    window.addEventListener("storage", fromOtherTab);
    return () => {
      window.removeEventListener(THEME_EVENT, sync);
      window.removeEventListener("storage", fromOtherTab);
    };
  }, []);
  return theme;
}

/**
 * Miniatura desenhada com os tokens do próprio tema (`data-theme` no elemento): fundo,
 * cartão, botão da marca e uma barra de dado. O automático mostra o claro e o escuro.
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

/** Cartão "Aparência" (Conta): troca na hora e fica lembrada neste navegador. */
export function ThemePicker() {
  const theme = useTheme();
  return (
    <section aria-labelledby="aparencia" className="bg-surface flex flex-col gap-3 rounded-2xl p-5">
      <div>
        <h2 id="aparencia" className="text-lg font-semibold">
          Aparência
        </h2>
        <p className="text-muted text-sm">
          Troca na hora e fica lembrada neste navegador. Nos temas Branco e Preto, só os dados
          (gráficos, ganho e perda) têm cor.
        </p>
      </div>
      <div
        role="radiogroup"
        aria-labelledby="aparencia"
        className="grid grid-cols-2 gap-3 sm:grid-cols-3"
      >
        {THEMES.map((option) => {
          const checked = option.id === theme;
          return (
            <button
              key={option.id}
              type="button"
              role="radio"
              aria-checked={checked}
              onClick={() => setTheme(option.id)}
              className="border-line hover:border-muted focus-visible:outline-brand aria-checked:border-brand aria-checked:ring-brand flex flex-col gap-2 rounded-xl border p-2 text-left focus-visible:outline-2 focus-visible:outline-offset-2 aria-checked:ring-1"
            >
              <Swatch id={option.id} />
              <span className="px-1">
                <span className="block text-sm font-medium">{option.label}</span>
                <span className="text-muted block text-xs">{option.hint}</span>
              </span>
            </button>
          );
        })}
      </div>
    </section>
  );
}

/** Atalho da barra lateral: percorre os temas para comparar sem sair da tela. */
export function ThemeCycleButton({ className = "" }: { className?: string }) {
  const theme = useTheme();
  const label = THEMES.find((option) => option.id === theme)?.label ?? "Automático";
  return (
    <button
      type="button"
      onClick={() => setTheme(nextTheme(theme))}
      aria-label={`Tema: ${label}. Trocar para o próximo tema`}
      className={`text-muted hover:text-ink focus-visible:outline-brand flex items-center gap-3 rounded-xl px-3 py-2 text-left text-sm font-medium focus-visible:outline-2 ${className}`}
    >
      <span
        aria-hidden="true"
        className="border-line block size-[18px] shrink-0 overflow-hidden rounded-full border"
      >
        <span className="bg-brand block h-full w-1/2" />
      </span>
      <span>Tema: {label}</span>
    </button>
  );
}
