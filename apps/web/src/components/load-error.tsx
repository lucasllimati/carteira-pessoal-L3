"use client";

import { useState } from "react";
import { BTN_SECONDARY } from "./ui";

/** Erro ao carregar um bloco: diz o que houve e oferece tentar de novo, sem sair da tela. */
export function LoadError({
  message,
  onRetry,
  className = "",
}: {
  message: string;
  onRetry: () => Promise<void>;
  className?: string;
}) {
  const [busy, setBusy] = useState(false);
  return (
    <div
      role="alert"
      className={`bg-surface flex flex-wrap items-center justify-between gap-3 rounded-2xl p-4 text-sm ${className}`}
    >
      <p className="text-loss">{message}</p>
      <button
        type="button"
        disabled={busy}
        onClick={async () => {
          setBusy(true);
          try {
            await onRetry();
          } finally {
            setBusy(false);
          }
        }}
        className={BTN_SECONDARY}
      >
        {busy ? "Tentando…" : "Tentar de novo"}
      </button>
    </div>
  );
}
