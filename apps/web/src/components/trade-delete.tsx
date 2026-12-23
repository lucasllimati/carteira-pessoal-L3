"use client";

import { useEffect, useId, useRef, useState } from "react";

import * as api from "@/lib/api";
import type { TradeItem } from "@/lib/api";
import { deleteAndRefresh, deleteNote, deleteQuestion } from "@/lib/trade-delete";

import { BTN_DANGER, BTN_SECONDARY } from "./ui";

/**
 * Excluir uma compra ou venda salva, com confirmação. A do arquivo fica lembrada: importar o
 * mesmo arquivo de novo não a traz de volta. A API recusa se vendas posteriores dependem dela.
 * Quem usa fecha a janela em `onDeleted`; se a janela fechar no meio, nada quebra.
 */
export function TradeDelete({
  trade,
  onDeleted,
}: {
  trade: TradeItem;
  onDeleted: () => Promise<void> | void;
}) {
  const ids = useId();
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const opener = useRef<HTMLButtonElement>(null);
  const wasConfirming = useRef(false);

  // Ao desistir ou errar, o botão focado some: o foco volta para "Excluir lançamento".
  useEffect(() => {
    if (wasConfirming.current && !confirming) opener.current?.focus();
    wasConfirming.current = confirming;
  }, [confirming]);

  async function remove() {
    setBusy(true);
    setError(null);
    const outcome = await deleteAndRefresh(() => api.deleteTrade(trade.id), onDeleted);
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
            {deleteQuestion(trade)}
          </p>
          <p id={`${ids}-n`} className="text-muted text-sm">
            {deleteNote(trade)}
          </p>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              autoFocus
              disabled={busy}
              onClick={() => void remove()}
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
          Excluir lançamento
        </button>
      )}
      <p role="alert" className="text-loss text-sm empty:hidden">
        {error}
      </p>
    </div>
  );
}
