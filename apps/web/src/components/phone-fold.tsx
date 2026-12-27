"use client";

import { type ReactNode, useId, useState } from "react";

import { ChevronRightIcon } from "./icons";
import { SUBTITLE } from "./ui";

/**
 * No celular, um cartão longo começa recolhido numa linha com o nome e o que ele responde.
 * De `md` para cima nada muda: o conteúdo aparece direto, sem o botão. Só CSS decide a largura,
 * então a tela não pula ao abrir.
 */
export function PhoneFold({
  title,
  hint,
  children,
}: {
  title: string;
  hint: string;
  children: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const id = useId();
  return (
    <div className="flex min-w-0 flex-col gap-3 md:contents">
      <button
        type="button"
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen(!open)}
        className="bg-surface focus-visible:outline-brand flex w-full items-center gap-3 rounded-2xl p-5 text-left focus-visible:outline-2 md:hidden"
      >
        <span className="min-w-0 flex-1">
          <span className="font-display block text-lg font-semibold">{title}</span>
          <span className={`${SUBTITLE} block`}>{open ? "Toque para recolher" : hint}</span>
        </span>
        <ChevronRightIcon
          className={`text-muted size-5 shrink-0 transition-transform motion-reduce:transition-none ${open ? "rotate-90" : ""}`}
        />
      </button>
      <div id={id} className={open ? "md:contents" : "max-md:hidden md:contents"}>
        {children}
      </div>
    </div>
  );
}
