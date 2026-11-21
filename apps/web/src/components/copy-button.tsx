"use client";

import { useEffect, useState } from "react";

/**
 * Copia um texto (valor do DARF, código, descrição do IRPF) e confirma na hora.
 * Com os valores ocultos, o botão some: copiar levaria o valor escondido.
 */
export function CopyButton({
  text,
  label,
  hidden = false,
  className = "",
}: {
  text: string;
  /** O que é copiado, para o leitor de tela ("Copiar valor do DARF"). */
  label: string;
  hidden?: boolean;
  className?: string;
}) {
  const [state, setState] = useState<"idle" | "copied" | "failed">("idle");

  useEffect(() => {
    if (state === "idle") return;
    const timer = window.setTimeout(() => setState("idle"), 2000);
    return () => window.clearTimeout(timer);
  }, [state]);

  if (hidden) return null;

  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setState("copied");
    } catch {
      setState("failed");
    }
  }

  return (
    <button
      type="button"
      onClick={copy}
      aria-label={label}
      className={`border-line hover:bg-mist focus-visible:outline-brand shrink-0 rounded-full border px-3 py-1 text-xs font-semibold focus-visible:outline-2 ${className}`}
    >
      <span aria-live="polite">
        {state === "copied" ? "Copiado" : state === "failed" ? "Não copiou" : "Copiar"}
      </span>
    </button>
  );
}
