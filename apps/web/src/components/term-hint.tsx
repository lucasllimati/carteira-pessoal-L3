"use client";

import { useEffect, useId, useRef, useState } from "react";

import { type GlossaryTerm, glossaryMeaning } from "@/lib/glossary";

/**
 * "?" ao lado de um termo: um toque abre o significado logo abaixo (o mesmo texto do
 * glossário), outro toque, Esc, um toque fora ou rolar a página fecha. O alvo de toque
 * tem 44 px; o círculo visível é menor para não pesar ao lado do título. A caixa é fixa
 * na tela e cabe nela (no celular, um "?" na borda direita não abre para fora).
 */
const WIDTH = 256;
const MARGIN = 8;

/** Onde a caixa abre: logo abaixo do "?", sem passar das bordas da tela. */
export function hintPosition(
  anchor: { left: number; bottom: number },
  viewport: number,
): { left: number; top: number; width: number } {
  const width = Math.min(WIDTH, viewport - 2 * MARGIN);
  const left = Math.max(MARGIN, Math.min(anchor.left, viewport - width - MARGIN));
  return { left, top: anchor.bottom + 4, width };
}

export function TermHint({ term, className = "" }: { term: GlossaryTerm; className?: string }) {
  return (
    <Hint label={`O que é ${term}?`} className={className}>
      <span className="font-semibold">{term}: </span>
      {glossaryMeaning(term)}
    </Hint>
  );
}

/** O "?" com a caixa: a mesma para os termos e para "como ler" dos gráficos. */
export function Hint({
  label,
  className = "",
  children,
}: {
  label: string;
  className?: string;
  children: React.ReactNode;
}) {
  const [place, setPlace] = useState<{ left: number; top: number; width: number } | null>(null);
  const open = place !== null;
  const id = useId();
  const box = useRef<HTMLSpanElement>(null);

  useEffect(() => {
    if (!open) return;
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") setPlace(null);
    }
    function onPointer(event: PointerEvent) {
      if (box.current && !box.current.contains(event.target as Node)) setPlace(null);
    }
    function onScroll() {
      setPlace(null);
    }
    document.addEventListener("keydown", onKey);
    document.addEventListener("pointerdown", onPointer);
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("pointerdown", onPointer);
      window.removeEventListener("scroll", onScroll);
    };
  }, [open]);

  return (
    <span ref={box} className={`relative inline-flex align-middle ${className}`}>
      <button
        type="button"
        aria-expanded={open}
        aria-controls={id}
        aria-label={label}
        onClick={(event) => {
          if (open) {
            setPlace(null);
            return;
          }
          const rect = event.currentTarget.getBoundingClientRect();
          setPlace(hintPosition(rect, window.innerWidth));
        }}
        className="focus-visible:outline-brand -m-2.5 inline-flex size-11 items-center justify-center rounded-full focus-visible:outline-2"
      >
        <span
          aria-hidden="true"
          className="inline-flex size-5 items-center justify-center rounded-full border border-current text-xs font-semibold opacity-70"
        >
          ?
        </span>
      </button>
      <span
        id={id}
        role="note"
        hidden={!open}
        style={place ?? undefined}
        className="bg-surface text-ink border-line fixed z-40 rounded-xl border p-3 text-left text-sm font-normal shadow-lg"
      >
        {children}
      </span>
    </span>
  );
}
