"use client";

import { useEffect, useId, useRef, useState } from "react";

import { deleteAndRefresh } from "@/lib/trade-delete";

import { BTN_DANGER, BTN_SECONDARY } from "./ui";

/**
 * Excluir um lançamento salvo (compra, venda, provento ou evento), com confirmação na própria
 * janela de edição: a pergunta e o que acontece depois vêm de quem usa. Se só a atualização da
 * tela falhar, a pessoa é avisada de que a exclusão valeu. Quem usa fecha a janela em
 * `onDeleted`; se a janela fechar no meio, nada quebra.
 */
export function RecordDelete({
  label,
  question,
  note,
  remove,
  onDeleted,
}: {
  /** Texto do botão: "Excluir lançamento", "Excluir provento"... */
  label: string;
  question: string;
  note: string;
  remove: () => Promise<void>;
  onDeleted: () => Promise<void> | void;
}) {
  const ids = useId();
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const opener = useRef<HTMLButtonElement>(null);
  const wasConfirming = useRef(false);

  // Ao desistir ou errar, o botão focado some: o foco volta para o botão de excluir.
  useEffect(() => {
    if (wasConfirming.current && !confirming) opener.current?.focus();
    wasConfirming.current = confirming;
  }, [confirming]);

  async function run() {
    setBusy(true);
    setError(null);
    const outcome = await deleteAndRefresh(remove, onDeleted);
    setBusy(false);
    if (outcome.ok) return;
    setError(outcome.message);
    setConfirming(false);
  }

  return (
    <div
      role="group"
      aria-label="Excluir"
      className="border-line flex flex-col gap-3 border-t pt-4"
    >
      {confirming ? (
        <div
          role="group"
          aria-labelledby={`${ids}-q`}
          aria-describedby={`${ids}-n`}
          className="flex flex-col gap-3"
        >
          <p id={`${ids}-q`} className="text-sm font-semibold">
            {question}
          </p>
          <p id={`${ids}-n`} className="text-muted text-sm">
            {note}
          </p>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              autoFocus
              disabled={busy}
              onClick={() => void run()}
              className={BTN_DANGER}
            >
              {busy ? "Excluindo…" : "Sim, excluir"}
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => setConfirming(false)}
              className={BTN_SECONDARY}
            >
              Não, manter
            </button>
          </div>
        </div>
      ) : (
        <button
          ref={opener}
          type="button"
          onClick={() => {
            setError(null);
            setConfirming(true);
          }}
          className={`${BTN_DANGER} self-start`}
        >
          {label}
        </button>
      )}
      <p role="alert" className="text-loss text-sm empty:hidden">
        {error}
      </p>
    </div>
  );
}
