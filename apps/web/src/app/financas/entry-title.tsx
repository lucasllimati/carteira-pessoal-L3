"use client";

import { useId, useState } from "react";

import { BTN_SECONDARY, FIELD, LABEL, ROW_LINK } from "@/components/ui";
import * as api from "@/lib/api";
import { entryName, entryOf } from "@/lib/entry-name";

/**
 * O nome que a pessoa dá a um lançamento ("Aspirador" em vez de "Amazon"). O texto do banco
 * fica guardado: é ele que evita repetir na importação.
 */
export function EntryTitle({
  item,
  busy,
  save,
}: {
  item: api.FinanceTransaction;
  busy: boolean;
  /** Roda a gravação e relê a tela; `false` se falhou (quem chama mostra o erro). */
  save: (action: () => Promise<unknown>) => Promise<boolean>;
}) {
  const key = useId();
  const [text, setText] = useState<string | null>(null);
  const store = async (title: string | null) => {
    if (await save(() => api.setTransactionTitle(item.id, title))) setText(null);
  };
  if (text === null)
    return (
      <div className="-ml-3 flex flex-wrap items-center">
        <button type="button" onClick={() => setText(item.title ?? "")} className={ROW_LINK}>
          {item.title ? "Mudar o nome" : "Dar um nome"}
          <span className="sr-only"> a {entryOf(item).name}</span>
        </button>
        {item.title && (
          <button
            type="button"
            disabled={busy}
            onClick={() => void store(null)}
            className={ROW_LINK}
          >
            Voltar para “{entryName(item.description).name}”
          </button>
        )}
      </div>
    );
  return (
    <form
      className="flex flex-wrap items-end gap-2"
      onSubmit={(event) => {
        event.preventDefault();
        void store(text.trim() || null);
      }}
    >
      <div className="min-w-0 flex-1 basis-56">
        <label htmlFor={key} className={LABEL}>
          O que foi esta compra ou este dinheiro?
        </label>
        <input
          id={key}
          autoFocus
          value={text}
          maxLength={80}
          onChange={(e) => setText(e.target.value)}
          placeholder="Aspirador de pó"
          className={FIELD}
        />
      </div>
      <button type="submit" disabled={busy} className={BTN_SECONDARY}>
        Salvar nome
      </button>
      <button type="button" onClick={() => setText(null)} className={ROW_LINK}>
        Cancelar
      </button>
    </form>
  );
}
