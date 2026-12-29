"use client";

import { useState } from "react";

import { Pulse } from "@/components/card";
import { LoadError } from "@/components/load-error";
import { Modal } from "@/components/modal";
import { BTN_LINK, BTN_PRIMARY, BTN_SECONDARY } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { count } from "@/lib/plural";
import { preselected, starterGroups, starterKey, starterResult } from "@/lib/starter";

/** Convite para criar as subcategorias prontas e, na janela, a escolha. */
export function StarterSection({ onDone }: { onDone: () => Promise<void> }) {
  const [open, setOpen] = useState(false);
  const [result, setResult] = useState("");
  return (
    <div className="bg-mist flex flex-wrap items-center justify-between gap-3 rounded-2xl p-4 text-sm">
      <div className="min-w-0 flex-1 basis-64">
        <p>
          <strong>Subcategorias prontas:</strong> Cabeleireiro em Cuidados pessoais, Farmácia em
          Saúde, Delivery em Alimentação… Escolha as que servem para você.
        </p>
        <p role="status" className="text-muted mt-1 empty:hidden">
          {result}
        </p>
      </div>
      <button type="button" onClick={() => setOpen(true)} className={BTN_SECONDARY}>
        Ver as prontas
      </button>
      <Modal open={open} onClose={() => setOpen(false)} title="Subcategorias prontas">
        {open && (
          <StarterLoader
            onSaved={async (text) => {
              setResult(text);
              setOpen(false);
              await onDone();
            }}
          />
        )}
      </Modal>
    </div>
  );
}

function StarterLoader({ onSaved }: { onSaved: (text: string) => Promise<void> }) {
  const { state, reload } = useResource(api.getStarter);
  if (state.kind === "loading") return <Pulse label="Carregando a lista…" className="h-80" />;
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  return <StarterForm items={state.data} onSaved={onSaved} />;
}

export function StarterForm({
  items,
  onSaved,
}: {
  items: api.StarterItem[];
  onSaved: (text: string) => Promise<void>;
}) {
  const [chosen, setChosen] = useState(() => preselected(items));
  const [fill, setFill] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const change = (keys: string[], on: boolean) =>
    setChosen((before) => {
      const next = new Set(before);
      for (const key of keys) {
        if (on) next.add(key);
        else next.delete(key);
      }
      return next;
    });

  async function save(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const picked = items.filter((item) => chosen.has(starterKey(item)));
      const done = await api.createStarter(picked, fill);
      api.financeChanged();
      await onSaved(starterResult(done));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não foi possível criar.");
      setBusy(false);
    }
  }

  return (
    <form onSubmit={(event) => void save(event)} className="flex flex-col gap-5 text-sm">
      <p className="text-muted">
        Desmarque o que não usa. Depois dá para mudar o nome ou apagar, sem perder lançamento.
      </p>
      {starterGroups(items).map((group) => {
        const free = group.items.filter((item) => !item.owned).map(starterKey);
        const all = free.every((key) => chosen.has(key));
        return (
          <fieldset key={group.key} className="flex flex-col gap-1">
            <legend className="font-semibold">
              {group.category}
              <span className="text-muted font-normal">
                {group.kind === "income" ? " · receita" : ""}
                {group.isNew ? " · categoria nova" : ""}
              </span>
            </legend>
            <div className="grid gap-x-4 sm:grid-cols-2">
              {group.items.map((item) => (
                <label key={item.name} className="flex min-h-9 items-start gap-2">
                  <input
                    type="checkbox"
                    disabled={item.owned || busy}
                    checked={item.owned || chosen.has(starterKey(item))}
                    onChange={(event) => change([starterKey(item)], event.target.checked)}
                    className="accent-brand mt-1.5 size-4 shrink-0"
                  />
                  <span className="min-w-0 py-1">
                    {item.name}
                    {item.owned && <span className="text-muted"> · já tem</span>}
                    {item.help && (
                      <span className="text-muted block text-xs break-words">{item.help}</span>
                    )}
                  </span>
                </label>
              ))}
            </div>
            {free.length > 1 && (
              <button
                type="button"
                disabled={busy}
                onClick={() => change(free, !all)}
                className={`${BTN_LINK} self-start`}
              >
                {all ? "Desmarcar todas" : "Marcar todas"}
                <span className="sr-only"> de {group.category}</span>
              </button>
            )}
          </fieldset>
        );
      })}
      <label className="border-line flex items-start gap-2 border-t pt-4">
        <input
          type="checkbox"
          checked={fill}
          disabled={busy}
          onChange={(event) => setFill(event.target.checked)}
          className="accent-brand mt-0.5 size-4 shrink-0"
        />
        <span>
          Preencher também os lançamentos dos últimos 24 meses
          <span className="text-muted block">
            Pelo nome do lugar, só onde a subcategoria está em branco. A categoria não muda.
          </span>
        </span>
      </label>
      {error && (
        <p role="alert" className="text-loss">
          {error}
        </p>
      )}
      <button
        type="submit"
        disabled={busy || (chosen.size === 0 && !fill)}
        className={`${BTN_PRIMARY} self-start`}
      >
        {busy
          ? "Criando…"
          : chosen.size > 0
            ? `Criar ${count(chosen.size, "subcategoria")}`
            : "Preencher os lançamentos"}
      </button>
    </form>
  );
}
