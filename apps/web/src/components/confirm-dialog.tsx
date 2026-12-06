"use client";

import { createContext, useCallback, useContext, useMemo, useRef, useState } from "react";

import { Modal } from "@/components/modal";
import { PRIMARY } from "@/components/trade-form";

type Ask = (
  question: string,
  options?: { confirmLabel?: string; title?: string },
) => Promise<boolean>;

const ConfirmContext = createContext<Ask | null>(null);

type Pending = { question: string; confirmLabel: string; title: string };

/**
 * Confirmação com a janela do próprio app (no lugar do `window.confirm`, que fica fora do
 * tema e é ruim no PWA). Uma só por tela: `useConfirm()` devolve `ask(pergunta)`, que
 * resolve `true` ao confirmar e `false` ao cancelar ou fechar.
 */
export function ConfirmProvider({ children }: { children: React.ReactNode }) {
  const [pending, setPending] = useState<Pending | null>(null);
  const resolver = useRef<((answer: boolean) => void) | null>(null);

  const finish = useCallback((answer: boolean) => {
    resolver.current?.(answer);
    resolver.current = null;
    setPending(null);
  }, []);

  const ask = useCallback<Ask>(
    (question, options) =>
      new Promise<boolean>((resolve) => {
        resolver.current?.(false);
        resolver.current = resolve;
        setPending({
          question,
          confirmLabel: options?.confirmLabel ?? "Confirmar",
          title: options?.title ?? "Confirmar",
        });
      }),
    [],
  );
  const value = useMemo(() => ask, [ask]);

  return (
    <ConfirmContext.Provider value={value}>
      {children}
      <Modal open={pending !== null} onClose={() => finish(false)} title={pending?.title ?? ""}>
        <p className="max-w-prose text-sm">{pending?.question}</p>
        <div className="flex flex-wrap justify-end gap-3">
          <button
            type="button"
            onClick={() => finish(false)}
            className="border-line hover:bg-mist focus-visible:outline-brand rounded-full border px-5 py-2.5 text-sm font-semibold focus-visible:outline-2"
          >
            Cancelar
          </button>
          <button type="button" onClick={() => finish(true)} className={PRIMARY}>
            {pending?.confirmLabel}
          </button>
        </div>
      </Modal>
    </ConfirmContext.Provider>
  );
}

export function useConfirm(): Ask {
  const ask = useContext(ConfirmContext);
  if (ask === null) throw new Error("useConfirm precisa do ConfirmProvider");
  return ask;
}
