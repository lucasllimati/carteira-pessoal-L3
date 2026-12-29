"use client";

import { useEffect, useId, useRef } from "react";

// `text-sm` e `text-xs` leem estas variáveis: tudo na janela cresce junto (não no celular). O espaço
// na rolagem deixa o campo em foco acima da barra de botões.
const LARGE =
  "w-[min(76rem,calc(100%-2rem))] sm:[--text-sm:1rem] sm:[--text-xs:0.875rem] sm:scroll-pb-28";

/**
 * Janela de formulário com o `<dialog>` nativo: prende o foco, fecha com Esc e devolve
 * o foco ao botão que abriu. No celular vira uma folha que sobe da borda de baixo.
 */
export function Modal({
  open,
  onClose,
  title,
  children,
  wide = false,
  large = false,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  children: React.ReactNode;
  /** Formulários com várias colunas (cadastro dos ativos). */
  wide?: boolean;
  /** Tela cheia de informação (o lançamento): quase a tela toda e letra um passo maior. */
  large?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
  }, [open]);

  return (
    <dialog
      ref={ref}
      onClose={onClose}
      aria-labelledby={titleId}
      className={`bg-surface text-ink backdrop:bg-ink/40 m-auto max-h-[92dvh] ${large ? LARGE : wide ? "w-[min(56rem,calc(100%-2rem))]" : "w-[min(34rem,calc(100%-2rem))]"} rounded-2xl p-0 shadow-2xl backdrop:backdrop-blur-sm max-sm:mb-0 max-sm:w-full max-sm:max-w-full max-sm:rounded-b-none`}
    >
      {open && (
        <div className="flex flex-col gap-5 p-5 sm:p-6">
          <div className="flex items-start justify-between gap-4">
            <h2 id={titleId} className="font-display text-xl font-semibold">
              {title}
            </h2>
            <button
              type="button"
              onClick={onClose}
              className="text-muted hover:bg-mist hover:text-ink focus-visible:outline-brand -m-1 min-h-11 min-w-11 rounded-full px-2.5 py-1 text-sm focus-visible:outline-2 sm:min-h-0 sm:min-w-0"
            >
              Fechar
            </button>
          </div>
          {children}
        </div>
      )}
    </dialog>
  );
}
