"use client";

import { useId, useState } from "react";

import { BTN_SECONDARY, FIELD, LABEL, NOTICE } from "@/components/ui";
import * as api from "@/lib/api";
import { phraseNotes } from "@/lib/entry-phrase";

/** O teto da API. */
const MAX = 120;

/** "mercado 120 ontem no pix": a frase preenche o formulário, e a pessoa confere e salva. */
export function EntryPhraseField({
  accountName,
  onRead,
}: {
  accountName: (id: string) => string;
  onRead: (read: api.EntryPhrase) => void;
}) {
  const help = useId();
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [read, setRead] = useState<api.EntryPhrase | null>(null);
  const { warn, notes } = read ? phraseNotes(read, accountName) : { warn: null, notes: [] };

  async function fill() {
    if (busy || text.trim() === "") return;
    setBusy(true);
    setError(null);
    try {
      const found = await api.readEntryPhrase(text.trim());
      setRead(found);
      onRead(found);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu certo.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="border-line flex flex-col gap-2 border-b pb-4">
      <div className="flex items-end gap-2">
        <label className={`${LABEL} min-w-0 flex-1`}>
          Escreva numa frase
          <input
            value={text}
            maxLength={MAX}
            aria-describedby={help}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key !== "Enter") return;
              // Enter aqui preenche; quem salva é o botão, depois de conferir.
              e.preventDefault();
              void fill();
            }}
            placeholder="mercado 120 ontem no pix"
            className={FIELD}
          />
        </label>
        <button
          type="button"
          disabled={busy || text.trim() === ""}
          onClick={() => void fill()}
          className={BTN_SECONDARY}
        >
          Preencher
        </button>
      </div>
      <p id={help} className="text-muted text-sm">
        Ou “tênis 300 em 3x no cartão”, “recebi 200 dia 5”. Nada é salvo até você conferir.
      </p>
      <div role="status" className="flex flex-col gap-2 text-sm empty:hidden">
        {warn && <p className={`${NOTICE} text-warn-ink`}>{warn}</p>}
        {read && (
          <p className="text-muted">{["Preenchido: confira abaixo.", ...notes].join(" ")}</p>
        )}
      </div>
      <p role="alert" className="text-loss text-sm empty:hidden">
        {error ?? ""}
      </p>
    </div>
  );
}
