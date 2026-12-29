"use client";

import { useEffect, useId, useRef, useState } from "react";

const WIDTH = 368;
const MARGIN = 8;
const ENOUGH = 320;

type Place = { left: number; width: number; maxHeight: number; top?: number; bottom?: number };

/** Abre abaixo do valor; sem espaço embaixo, acima. Nunca passa das bordas da tela. */
export function detailsPosition(
  anchor: { right: number; top: number; bottom: number },
  viewport: { width: number; height: number },
): Place {
  const width = Math.min(WIDTH, viewport.width - 2 * MARGIN);
  const left = Math.max(MARGIN, Math.min(anchor.right, viewport.width - MARGIN) - width);
  const below = viewport.height - anchor.bottom - MARGIN;
  const above = anchor.top - MARGIN;
  return below >= ENOUGH || below >= above
    ? { left, width, maxHeight: below, top: anchor.bottom }
    : { left, width, maxHeight: above, bottom: viewport.height - anchor.top };
}

/**
 * Um valor que mostra a própria conta: passar o mouse abre a caixa e sair fecha; clique, toque
 * ou Enter a deixa aberta até outro clique, Esc, um toque fora ou rolar a página.
 */
export function ValueDetails({
  label,
  value,
  children,
}: {
  /** O que a caixa explica, para o leitor de tela: "a conta do total normal de ITSA4". */
  label: string;
  value: string;
  children: React.ReactNode;
}) {
  const [place, setPlace] = useState<Place | null>(null);
  const [pinned, setPinned] = useState(false);
  const open = place !== null;
  const id = useId();
  const root = useRef<HTMLSpanElement>(null);
  const button = useRef<HTMLButtonElement>(null);

  const show = () => {
    const rect = button.current?.getBoundingClientRect();
    if (rect) {
      setPlace(detailsPosition(rect, { width: window.innerWidth, height: window.innerHeight }));
    }
  };
  const close = () => {
    setPlace(null);
    setPinned(false);
  };

  useEffect(() => {
    if (!open) return;
    const outside = (target: EventTarget | null) =>
      !(target instanceof Node && root.current?.contains(target));
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") close();
    };
    const onOutside = (event: Event) => {
      if (outside(event.target)) close();
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("pointerdown", onOutside);
    document.addEventListener("focusin", onOutside);
    // `capture`: a tabela também rola para os lados, e a caixa é fixa na tela.
    window.addEventListener("scroll", onOutside, { passive: true, capture: true });
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("pointerdown", onOutside);
      document.removeEventListener("focusin", onOutside);
      window.removeEventListener("scroll", onOutside, { capture: true });
    };
  }, [open]);

  return (
    <span
      ref={root}
      // `relative`: o texto para leitor de tela não escapa da tabela que rola.
      className="relative inline-block"
      onPointerEnter={(event) => {
        if (event.pointerType === "mouse" && !open) show();
      }}
      onPointerLeave={(event) => {
        if (event.pointerType === "mouse" && !pinned) close();
      }}
    >
      <button
        ref={button}
        type="button"
        aria-expanded={open}
        aria-controls={open ? id : undefined}
        onClick={() => {
          if (pinned) return close();
          setPinned(true);
          if (!open) show();
        }}
        className="focus-visible:outline-brand decoration-muted min-h-6 cursor-help rounded underline decoration-dotted underline-offset-4 focus-visible:outline-2"
      >
        {value}
        <span className="sr-only">: ver {label}</span>
      </button>
      {open && (
        <div
          id={id}
          role="region"
          aria-label={label}
          tabIndex={0}
          style={place}
          className="bg-surface text-ink border-line focus-visible:outline-brand fixed z-40 overflow-y-auto rounded-xl border p-4 text-left text-sm font-normal whitespace-normal shadow-lg focus-visible:outline-2"
        >
          {children}
        </div>
      )}
    </span>
  );
}
