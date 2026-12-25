"use client";

import { useState } from "react";

import { usePortfolio } from "@/components/portfolio-provider";
import { FIELD } from "@/components/trade-form";
import { BTN_LINK, BTN_SECONDARY } from "@/components/ui";
import { readOwn, writeOwn } from "@/lib/person-store";
import {
  type Filters,
  FILTERS_KEY,
  hasFilter,
  MAX_NAME,
  MAX_SAVED,
  readSaved,
  type SavedFilter,
  withSaved,
} from "@/lib/transaction-filters";

/** Os filtros que a pessoa guardou, num toque, e "Guardar filtro" quando há um em uso. */
export function SavedFilters({
  current,
  onApply,
}: {
  current: Filters;
  onApply: (filters: Filters) => void;
}) {
  const { session } = usePortfolio();
  const email = session.kind === "signed-in" ? session.account.email : "";
  // A aba só monta com sessão, no navegador.
  const [saved, setSaved] = useState<SavedFilter[]>(() => readSaved(readOwn(FILTERS_KEY, email)));
  const [name, setName] = useState<string | null>(null);

  function save(next: SavedFilter[]) {
    writeOwn(FILTERS_KEY, email, next.length === 0 ? null : JSON.stringify(next));
    setSaved(next);
  }

  const same = saved.some((item) => JSON.stringify(item.filters) === JSON.stringify(current));
  const canSave = hasFilter(current) && !same && saved.length < MAX_SAVED;
  if (saved.length === 0 && !canSave) return null;
  return (
    <div className="flex flex-wrap items-center gap-2 text-sm">
      {saved.length > 0 && <span className="text-muted">Guardados:</span>}
      {saved.map((item) => (
        <span key={item.name} className="border-line flex items-center rounded-full border">
          <button
            type="button"
            onClick={() => onApply(item.filters)}
            className="focus-visible:outline-brand min-h-11 rounded-full py-1 pr-1 pl-3 font-medium focus-visible:outline-2 sm:min-h-8"
          >
            {item.name}
          </button>
          <button
            type="button"
            onClick={() => save(saved.filter((other) => other.name !== item.name))}
            aria-label={`Apagar o filtro ${item.name}`}
            className="text-muted hover:text-ink focus-visible:outline-brand min-h-11 rounded-full px-3 focus-visible:outline-2 sm:min-h-8"
          >
            ×
          </button>
        </span>
      ))}
      {canSave && name === null && (
        <button type="button" onClick={() => setName("")} className={BTN_LINK}>
          Guardar este filtro
        </button>
      )}
      {canSave && name !== null && (
        <form
          className="flex flex-wrap items-center gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            if (!name.trim()) return;
            save(withSaved(saved, { name: name.trim(), filters: current }));
            setName(null);
          }}
        >
          <input
            autoFocus
            aria-label="Nome do filtro"
            placeholder="Saúde em 2026"
            maxLength={MAX_NAME}
            value={name}
            onChange={(event) => setName(event.target.value)}
            className={`${FIELD} w-48`}
          />
          <button type="submit" disabled={!name.trim()} className={BTN_SECONDARY}>
            Guardar
          </button>
          <button type="button" onClick={() => setName(null)} className={BTN_LINK}>
            Cancelar
          </button>
        </form>
      )}
    </div>
  );
}
