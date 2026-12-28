"use client";

import { useCallback, useState } from "react";

import { LoadError } from "@/components/load-error";
import { FIELD, LABEL } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { entryOf } from "@/lib/entry-name";
import { formatDate } from "@/lib/format";
import { sourceName } from "@/lib/funding";
import { whenFree } from "@/lib/when-free";

/** A entrada que pagou este gasto: a da ordem ou a que a pessoa escolher. Grava na hora. */
export function PaidBySection({ id, money }: { id: string; money: (value: string) => string }) {
  const load = useCallback(() => whenFree(() => api.getPaidBy(id)), [id]);
  const { state, reload } = useResource(load);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<{ text: string; bad: boolean } | null>(null);
  if (state.kind === "loading")
    return (
      <p role="status" className="text-muted text-sm">
        Vendo de onde saiu…
      </p>
    );
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  const { flows, options, chosen_id } = state.data;
  const byId = new Map(options.map((item) => [item.id, item]));
  async function choose(income: string) {
    setBusy(true);
    setNote(null);
    try {
      await api.choosePaidBy(id, income || null);
      await reload();
      setNote({ text: "Salvo.", bad: false });
    } catch (err) {
      setNote({ text: err instanceof Error ? err.message : "Não deu certo.", bad: true });
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      {flows.length > 0 && (
        <ul className="flex flex-col gap-1 text-sm">
          {flows.map((flow, index) => (
            <li key={index} className="flex justify-between gap-3">
              <span className="min-w-0 break-words">
                {flow.source === "taken" ? "Dinheiro da caixinha" : sourceName(flow, byId)}
              </span>
              <span className="shrink-0 tabular-nums">{money(flow.amount)}</span>
            </li>
          ))}
        </ul>
      )}
      <label className={LABEL}>
        Foi pago com
        <select
          value={chosen_id ?? ""}
          disabled={busy}
          onChange={(e) => void choose(e.target.value)}
          className={FIELD}
        >
          <option value="">A ordem das minhas rendas</option>
          {options.map((item) => (
            <option key={item.id} value={item.id}>
              {formatDate(item.posted_on)} · {entryOf(item).name} · {money(item.amount)}
            </option>
          ))}
        </select>
      </label>
      <p className="text-muted text-sm">
        Muda só o caminho do dinheiro no Resumo, na hora. Se a entrada não cobrir tudo, o resto
        segue a ordem.
      </p>
      {note && (
        <p
          role={note.bad ? "alert" : "status"}
          className={`text-sm ${note.bad ? "text-loss" : ""}`}
        >
          {note.text}
        </p>
      )}
    </>
  );
}
