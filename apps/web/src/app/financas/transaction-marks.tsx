"use client";

import { useState } from "react";

import * as api from "@/lib/api";
import { parseTags, tagError } from "@/lib/tags";

const LINK = "text-brand text-sm font-medium hover:underline";

/** Etiquetas e "conferido" de um lançamento: mostra e edita na própria linha. */
export function TransactionMarks({
  item,
  onSaved,
}: {
  item: api.FinanceTransaction;
  onSaved: () => Promise<void>;
}) {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  // A marca aparece no clique; se o servidor recusar, volta ao que estava.
  const [pending, setPending] = useState<boolean | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function save(tags: string[], reconciled: boolean) {
    const problem = tagError(tags);
    if (problem) {
      setError(problem);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api.setTransactionMarks(item.id, tags, reconciled);
      await onSaved();
      setOpen(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu certo.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-2 sm:basis-full">
      <label className="flex items-center gap-1.5 py-1 text-sm">
        <input
          type="checkbox"
          checked={pending ?? item.reconciled}
          disabled={busy}
          onChange={(event) => {
            const checked = event.target.checked;
            setPending(checked);
            void save(item.tags, checked).finally(() => setPending(null));
          }}
          className="accent-brand size-4"
        />
        Conferido<span className="sr-only">: {item.description}</span>
      </label>
      {item.tags.map((tag) => (
        <span key={tag} className="bg-mist rounded-full px-2 py-0.5 text-xs font-medium">
          {tag}
        </span>
      ))}
      {open ? (
        <form
          className="flex flex-wrap items-center gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            void save(parseTags(text), item.reconciled);
          }}
        >
          <input
            autoFocus
            aria-label={`Etiquetas de ${item.description}, separadas por vírgula`}
            value={text}
            onChange={(event) => setText(event.target.value)}
            placeholder="viagem, saúde"
            className="border-line bg-bg focus-visible:outline-brand w-52 rounded-lg border px-2 py-1 text-sm focus-visible:outline-2"
          />
          <button type="submit" disabled={busy} className={LINK}>
            Salvar
          </button>
          <button type="button" onClick={() => setOpen(false)} className="text-muted text-sm">
            Cancelar
          </button>
        </form>
      ) : (
        <button
          type="button"
          onClick={() => {
            setText(item.tags.join(", "));
            setError(null);
            setOpen(true);
          }}
          aria-label={`Etiquetas de ${item.description}`}
          className={LINK}
        >
          {item.tags.length ? "Mudar etiquetas" : "+ etiqueta"}
        </button>
      )}
      {error && (
        <p role="alert" className="text-loss basis-full text-sm">
          {error}
        </p>
      )}
    </div>
  );
}
