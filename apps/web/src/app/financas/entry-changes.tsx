"use client";

import { useState } from "react";

import * as api from "@/lib/api";
import { changeText } from "@/lib/entry-changes";
import { when } from "@/lib/admin";

/** "O que mudou": só um link; a lista é pedida ao abrir. A janela do lançamento sempre mostra
 * os valores, então aqui também. */
export function EntryChanges({ item }: { item: api.FinanceTransaction }) {
  const [list, setList] = useState<api.EntryChange[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function open() {
    setBusy(true);
    setError(null);
    try {
      setList(await api.listEntryChanges(item.id));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu certo.");
    } finally {
      setBusy(false);
    }
  }

  if (list === null) {
    return (
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          disabled={busy}
          onClick={() => void open()}
          className="text-brand text-sm font-medium hover:underline"
        >
          O que mudou
        </button>
        {error && (
          <span role="alert" className="text-loss text-sm">
            {error}
          </span>
        )}
      </div>
    );
  }
  return (
    <section aria-label="O que mudou" className="text-sm">
      <p className="font-medium">O que mudou</p>
      {list.length === 0 ? (
        <p className="text-muted">Nada mudou desde que o app passou a anotar.</p>
      ) : (
        <ul className="divide-line max-h-60 divide-y overflow-y-auto">
          {list.map((change, index) => (
            <li key={index} className="py-2 break-words">
              {changeText(change, item.currency, false)}
              <span className="text-muted block">{when(change.changed_at)}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
