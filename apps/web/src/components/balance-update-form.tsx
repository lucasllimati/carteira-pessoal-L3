"use client";

import { useCallback, useState } from "react";

import * as api from "@/lib/api";
import { type BalanceUpdate, balanceUpdates } from "@/lib/balance-update";
import { formatDate, formatMoney } from "@/lib/format";
import { parseDecimalInput, todayIso } from "@/lib/forms";
import { count } from "@/lib/plural";

import { LoadError } from "./load-error";
import { MoneyInput } from "./number-input";
import { FIELD, PRIMARY } from "./trade-form";
import { NOTICE } from "./ui";
import { useResource } from "./use-resource";

const SOURCE: Record<BalanceUpdate["source"], string> = {
  fund: "cota publicada pela CVM",
  treasury: "preço de resgate do Tesouro",
  curve: "estimativa pela taxa combinada",
};

/** Os saldos parados que o app sabe calcular, para conferir e gravar de uma vez. */
export function BalanceUpdateForm({
  quotes,
  onSaved,
}: {
  quotes: boolean;
  onSaved: () => Promise<void>;
}) {
  const load = useCallback(
    async () => balanceUpdates(await api.listHoldings(quotes), todayIso()),
    [quotes],
  );
  const { state, reload } = useResource(load);
  if (state.kind === "loading") return <p role="status">Calculando os saldos…</p>;
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  return <BalanceUpdateList {...state.data} quotes={quotes} onSaved={onSaved} />;
}

export function BalanceUpdateList({
  ready,
  missing,
  quotes,
  onSaved,
}: {
  ready: BalanceUpdate[];
  missing: string[];
  quotes: boolean;
  onSaved: () => Promise<void>;
}) {
  // O preço publicado vem marcado; a estimativa espera a pessoa conferir no banco.
  const [chosen, setChosen] = useState(
    () => new Set(ready.filter((u) => u.official).map((u) => u.id)),
  );
  const [typed, setTyped] = useState<Record<string, string>>({});
  const [saved, setSaved] = useState<ReadonlySet<string>>(new Set());
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const left = ready.filter((u) => !saved.has(u.id));
  const marked = left.filter((u) => chosen.has(u.id));

  async function save() {
    const values = marked.map((u) => ({
      update: u,
      amount: typed[u.id] === undefined ? u.value : parseDecimalInput(typed[u.id], 2),
    }));
    const wrong = values.find((v) => v.amount === null);
    if (wrong) {
      setError(`Confira o valor de ${wrong.update.name}.`);
      return;
    }
    setBusy(true);
    setError(null);
    const done = new Set(saved);
    try {
      for (const { update, amount } of values) {
        await api.addHoldingEntry(update.id, {
          entry_date: update.day,
          kind: "balance",
          amount: amount!,
        });
        done.add(update.id);
      }
      await onSaved();
    } catch (err) {
      // O que já foi gravado sai da lista: tentar de novo não repete.
      setError(err instanceof Error ? err.message : "Não deu para salvar.");
    } finally {
      setSaved(done);
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-4 text-sm">
      {left.length === 0 ? (
        <p>O app não sabe calcular nenhum dos saldos parados.</p>
      ) : (
        <>
          <p className="text-muted">
            Valores antes do imposto. Os publicados já vêm marcados; nas estimativas, compare com o
            app do banco e corrija se precisar.
          </p>
          <ul className="divide-line divide-y">
            {left.map((update) => (
              <li key={update.id} className="flex flex-wrap items-center gap-3 py-3">
                <label className="flex min-w-0 flex-1 basis-56 items-start gap-3">
                  <input
                    type="checkbox"
                    checked={chosen.has(update.id)}
                    onChange={(e) => {
                      const next = new Set(chosen);
                      if (e.target.checked) next.add(update.id);
                      else next.delete(update.id);
                      setChosen(next);
                    }}
                    className="accent-brand mt-0.5 size-5"
                  />
                  <span className="min-w-0">
                    <span className="block font-medium break-words">{update.name}</span>
                    <span className="text-muted block">
                      {SOURCE[update.source]}, em {formatDate(update.day)} · antes:{" "}
                      {formatMoney(update.previous, "BRL")}
                    </span>
                  </span>
                </label>
                <MoneyInput
                  aria-label={`Saldo de ${update.name} (R$)`}
                  value={typed[update.id] ?? update.value.replace(".", ",")}
                  onChange={(e) => setTyped({ ...typed, [update.id]: e.target.value })}
                  className={`${FIELD} w-36 text-right tabular-nums`}
                />
              </li>
            ))}
          </ul>
        </>
      )}
      {missing.length > 0 && (
        <p className={NOTICE}>
          Sem valor para sugerir: {missing.join(", ")}.{" "}
          {quotes
            ? "Informe a taxa ou o título em Editar, ou digite o saldo."
            : "Com as cotações ligadas, o app busca o preço do Tesouro e a cota dos fundos."}
        </p>
      )}
      {error && (
        <p role="alert" className="text-loss">
          {error}
        </p>
      )}
      {left.length > 0 && (
        <button
          type="button"
          disabled={busy || marked.length === 0}
          onClick={() => void save()}
          className={`${PRIMARY} self-start`}
        >
          {busy ? "Salvando…" : `Salvar ${count(marked.length, "saldo")}`}
        </button>
      )}
    </div>
  );
}
