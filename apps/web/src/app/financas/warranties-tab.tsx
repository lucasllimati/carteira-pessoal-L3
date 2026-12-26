"use client";

import { useState } from "react";

import { useConfirm } from "@/components/confirm-dialog";
import { LoadError } from "@/components/load-error";
import {
  BTN_PRIMARY,
  BTN_SECONDARY,
  CARD,
  CARD_TITLE,
  FIELD,
  LABEL,
  ROW_ACTION,
  SUBTITLE,
} from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { formatDate } from "@/lib/format";
import { todayIso } from "@/lib/forms";
import { RECEIPT_ACCEPT, receiptError } from "@/lib/receipts";
import { warrantyEnd } from "@/lib/reminders";
import { saveFile } from "@/lib/save-file";

/** Garantias e notas (H12): o que comprou, até quando vale e a foto ou o PDF da nota. */
export function WarrantiesTab() {
  const { state, reload } = useResource(api.listWarranties);
  if (state.kind === "loading") {
    return (
      <div role="status" className="bg-surface h-48 animate-pulse rounded-2xl">
        <span className="sr-only">Carregando as garantias…</span>
      </div>
    );
  }
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  return <WarrantyList items={state.data} onChanged={reload} />;
}

export function WarrantyList({
  items,
  onChanged,
}: {
  items: api.Warranty[];
  onChanged: () => Promise<unknown>;
}) {
  const ask = useConfirm();
  const [editing, setEditing] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const today = todayIso();
  const past = (item: api.Warranty) => item.ends_on < today;
  // As que ainda valem primeiro, a que acaba antes em cima; as vencidas ficam no fim.
  const sorted = [...items.filter((i) => !past(i)), ...items.filter(past).reverse()];

  async function run(action: () => Promise<unknown>): Promise<void> {
    setBusy(true);
    setError(null);
    try {
      await action();
      setEditing(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu certo.");
    } finally {
      await onChanged();
      setBusy(false);
    }
  }

  const save = (current: api.Warranty | null, body: api.WarrantyInput, file: File | null) =>
    run(async () => {
      const saved = current
        ? await api.updateWarranty(current.id, body)
        : await api.createWarranty(body);
      if (!file) return;
      try {
        await api.saveWarrantyFile(saved.id, file);
      } catch (err) {
        // A garantia já está salva: fecha o formulário, para um novo envio não criar outra.
        setEditing(null);
        const why = err instanceof Error ? err.message : "";
        throw new Error(`A garantia foi salva, mas a nota não. ${why}`.trim());
      }
    });

  const remove = async (item: api.Warranty) => {
    const sure = await ask("A garantia e a nota guardada são apagadas de vez.", {
      title: `Apagar "${item.name}"?`,
      confirmLabel: "Apagar",
    });
    if (sure) await run(() => api.deleteWarranty(item.id));
  };

  return (
    <section aria-labelledby="garantias" className={CARD}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1 basis-64">
          <h2 id="garantias" className={CARD_TITLE}>
            Garantias e notas
          </h2>
          <p className={SUBTITLE}>
            Guarde a nota do que comprou e até quando a garantia vale. O app avisa 30 dias antes de
            acabar. O nome e a nota ficam cifrados.
          </p>
        </div>
        {editing !== "new" && (
          <button type="button" onClick={() => setEditing("new")} className={BTN_SECONDARY}>
            Adicionar garantia
          </button>
        )}
      </div>
      <p role="alert" className="text-loss text-sm empty:hidden">
        {error ?? ""}
      </p>
      {editing === "new" && (
        <WarrantyForm
          busy={busy}
          onSave={(body, file) => save(null, body, file)}
          onCancel={() => setEditing(null)}
        />
      )}
      {items.length === 0 && editing !== "new" && (
        <p className="text-muted text-sm">
          Nenhuma garantia ainda. Comece pela última compra cara: celular, geladeira, notebook.
        </p>
      )}
      {sorted.length > 0 && (
        <ul className="divide-line divide-y">
          {sorted.map((item) => {
            const end = warrantyEnd(item.ends_on, today);
            return (
              <li key={item.id} className="flex flex-col gap-3 py-3 first:pt-0 last:pb-0">
                <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-1 text-sm">
                  <div className="min-w-0 flex-1 basis-56">
                    <h3 className="text-base font-semibold break-words">{item.name}</h3>
                    <p className="text-muted">Comprado em {formatDate(item.bought_on)}</p>
                    <p className={end.soon ? "text-warn-ink font-medium" : "text-muted"}>
                      A garantia {end.text}
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-3">
                    {item.kind && (
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() =>
                          void run(async () => saveFile(await api.downloadWarrantyFile(item)))
                        }
                        className={ROW_ACTION}
                      >
                        Baixar nota<span className="sr-only"> de {item.name}</span>
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => setEditing(editing === item.id ? null : item.id)}
                      className={ROW_ACTION}
                    >
                      Editar<span className="sr-only"> {item.name}</span>
                    </button>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void remove(item)}
                      className={ROW_ACTION}
                    >
                      Apagar<span className="sr-only"> {item.name}</span>
                    </button>
                  </div>
                </div>
                {editing === item.id && (
                  <WarrantyForm
                    current={item}
                    busy={busy}
                    onSave={(body, file) => save(item, body, file)}
                    onCancel={() => setEditing(null)}
                  />
                )}
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}

function WarrantyForm({
  current,
  busy,
  onSave,
  onCancel,
}: {
  current?: api.Warranty;
  busy: boolean;
  onSave: (body: api.WarrantyInput, file: File | null) => Promise<void>;
  onCancel: () => void;
}) {
  const [name, setName] = useState(current?.name ?? "");
  const [boughtOn, setBoughtOn] = useState(current?.bought_on ?? todayIso());
  const [endsOn, setEndsOn] = useState(current?.ends_on ?? "");
  const [file, setFile] = useState<File | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!name.trim()) return setMessage("Diga o que você comprou.");
    if (!boughtOn || !endsOn) return setMessage("Preencha o dia da compra e o fim da garantia.");
    if (endsOn < boughtOn) return setMessage("A garantia não pode acabar antes da compra.");
    const problem = file && receiptError(file);
    if (problem) return setMessage(problem);
    setMessage(null);
    void onSave({ name: name.trim(), bought_on: boughtOn, ends_on: endsOn }, file);
  }

  return (
    <form
      onSubmit={submit}
      noValidate
      aria-label={current ? `Garantia de ${current.name}` : "Nova garantia"}
      className="bg-mist flex flex-col gap-4 rounded-xl p-4"
    >
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <label className={LABEL}>
          O que é
          <input
            value={name}
            maxLength={80}
            onChange={(event) => setName(event.target.value)}
            placeholder="Ex.: geladeira"
            className={FIELD}
          />
        </label>
        <label className={LABEL}>
          Comprado em
          <input
            type="date"
            max={todayIso()}
            value={boughtOn}
            onChange={(event) => setBoughtOn(event.target.value)}
            className={FIELD}
          />
        </label>
        <label className={LABEL}>
          Garantia até
          <input
            type="date"
            min={boughtOn}
            value={endsOn}
            onChange={(event) => setEndsOn(event.target.value)}
            className={FIELD}
          />
        </label>
      </div>
      <label className={LABEL}>
        {current?.kind ? "Trocar a nota (opcional)" : "Foto ou PDF da nota (opcional, até 2 MB)"}
        <input
          type="file"
          accept={RECEIPT_ACCEPT}
          onChange={(event) => setFile(event.target.files?.[0] ?? null)}
          className="text-sm"
        />
      </label>
      <p role="alert" className="text-loss text-sm empty:hidden">
        {message ?? ""}
      </p>
      <div className="flex flex-wrap gap-3">
        <button type="submit" disabled={busy} className={BTN_PRIMARY}>
          {busy ? "Salvando…" : "Salvar"}
        </button>
        <button type="button" onClick={onCancel} className={BTN_SECONDARY}>
          Cancelar
        </button>
      </div>
    </form>
  );
}
