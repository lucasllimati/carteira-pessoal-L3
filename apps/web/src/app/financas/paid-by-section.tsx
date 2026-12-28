"use client";

import { useCallback, useState } from "react";

import { LoadError } from "@/components/load-error";
import { FIELD, LABEL } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { entryOf } from "@/lib/entry-name";
import { formatDate, formatMonthLong } from "@/lib/format";
import { todayIso } from "@/lib/forms";
import { sourceName } from "@/lib/funding";
import { whenFree } from "@/lib/when-free";

/** A entrada ou o resgate que pagou este gasto: o automático ou o que a pessoa escolher. Grava na
 * hora. */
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
  const { flows, options, chosen_id, withdrawal_ids, invoice } = state.data;
  const taken = options.filter((item) => withdrawal_ids.includes(item.id));
  const incomes = options.filter((item) => !withdrawal_ids.includes(item.id));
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
  // Fatura que ainda vai vencer: o que falta não saiu do que a pessoa tinha, só não foi pago.
  const later = invoice !== null && invoice > todayIso().slice(0, 7);
  const known = later ? flows.filter((flow) => flow.source_id !== null) : flows;
  const group = (label: string, items: api.FinanceTransaction[]) =>
    items.length > 0 && (
      <optgroup label={label}>
        {items.map((item) => (
          <option key={item.id} value={item.id}>
            {formatDate(item.posted_on)} · {entryOf(item).name} · {money(item.amount)}
          </option>
        ))}
      </optgroup>
    );
  return (
    <>
      {invoice && (
        <p className="text-sm">
          Compra no cartão: o dinheiro {later ? "só sai" : "sai"} na fatura de{" "}
          {formatMonthLong(invoice)}.
          {later && " Até lá, o app usa os resgates e as rendas que entrarem."}
        </p>
      )}
      {known.length > 0 && (
        <ul className="flex flex-col gap-1 text-sm">
          {known.map((flow, index) => (
            <li key={index} className="flex justify-between gap-3">
              <span className="min-w-0 break-words">
                {sourceName(flow, byId)}
                {flow.source === "taken" && <span className="text-muted"> · resgate</span>}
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
          <option value="">Automático</option>
          {group("Resgates", taken)}
          {group("Rendas", incomes)}
        </select>
      </label>
      <p className="text-muted text-sm">
        No automático, primeiro saem os resgates do mês e depois as rendas, na sua ordem. Não
        precisa confirmar: escolha só quando foi diferente. Saldo e gasto não mudam.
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
