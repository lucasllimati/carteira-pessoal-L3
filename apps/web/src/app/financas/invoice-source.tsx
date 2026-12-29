"use client";

import { useCallback, useState } from "react";

import { LoadError } from "@/components/load-error";
import { CARD, CARD_TITLE, FIELD, LABEL, SUBTITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { sourceName } from "@/lib/funding";
import { count } from "@/lib/plural";
import { whenFree } from "@/lib/when-free";

import { SourceOptions } from "./source-options";

/** Que dinheiro paga a fatura inteira: uma escolha para todas as compras dela. */
export function InvoiceSource({
  cardId,
  month,
  money,
}: {
  cardId: string;
  month: string;
  money: (value: string) => string;
}) {
  const load = useCallback(
    () => whenFree(() => api.getInvoicePaidBy(cardId, month)),
    [cardId, month],
  );
  const { state, reload } = useResource(load);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<{ text: string; bad: boolean } | null>(null);
  if (state.kind === "loading")
    return (
      <div role="status" className="bg-surface h-32 animate-pulse rounded-2xl">
        <span className="sr-only">Vendo o que paga a fatura…</span>
      </div>
    );
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  const { data } = state;
  if (data.purchases === 0) return null;

  async function choose(income: string) {
    setBusy(true);
    setNote(null);
    try {
      await api.chooseInvoicePaidBy(cardId, month, income || null);
      await reload();
      setNote({ text: "Salvo para a fatura inteira.", bad: false });
    } catch (err) {
      setNote({ text: err instanceof Error ? err.message : "Não deu certo.", bad: true });
    } finally {
      setBusy(false);
    }
  }
  return <InvoiceSourceCard data={data} money={money} busy={busy} note={note} onChoose={choose} />;
}

/** Escolheram dinheiros diferentes, ou chegou compra depois da escolha. */
const MIXED = "mixed";

export function InvoiceSourceCard({
  data,
  money,
  busy,
  note,
  onChoose,
}: {
  data: api.InvoicePaidBy;
  money: (value: string) => string;
  busy: boolean;
  note: { text: string; bad: boolean } | null;
  onChoose: (income: string) => Promise<void>;
}) {
  const byId = new Map(data.options.map((item) => [item.id, item]));
  const mixed = data.chosen > 0 && data.chosen_id === null;
  return (
    <section aria-labelledby="paga-a-fatura" className={CARD}>
      <div>
        <h2 id="paga-a-fatura" className={CARD_TITLE}>
          O que paga esta fatura
        </h2>
        <p className={SUBTITLE}>
          As compras no cartão são uma dívida: quem recebe o dinheiro é a fatura. Escolha uma vez e
          vale para {count(data.purchases, "compra", "compras")}. Saldo e gasto não mudam.
        </p>
      </div>
      <label className={LABEL}>
        Renda ou resgate
        <select
          value={mixed ? MIXED : (data.chosen_id ?? "")}
          disabled={busy}
          onChange={(e) => void onChoose(e.target.value)}
          className={FIELD}
        >
          {mixed && (
            <option value={MIXED} disabled>
              {data.chosen} de {data.purchases} compras com escolha própria
            </option>
          )}
          <option value="">Automático</option>
          <SourceOptions options={data.options} withdrawals={data.withdrawal_ids} money={money} />
        </select>
      </label>
      {data.flows.some((flow) => flow.source_id !== null) && (
        <ul aria-label="De onde sai" className="flex flex-col gap-1 text-sm">
          {data.flows.map((flow, index) => (
            <li key={index} className="flex justify-between gap-3">
              <span className="min-w-0 break-words">{sourceName(flow, byId)}</span>
              <span className="shrink-0 tabular-nums">{money(flow.amount)}</span>
            </li>
          ))}
        </ul>
      )}
      <p className="text-muted text-sm">
        O que a escolha não cobrir segue a ordem das rendas. Compra que chegar depois entra no
        automático: escolha de novo para incluí-la.
      </p>
      <p
        role={note?.bad ? "alert" : "status"}
        className={`text-sm empty:hidden ${note?.bad ? "text-loss" : ""}`}
      >
        {note?.text ?? ""}
      </p>
    </section>
  );
}
