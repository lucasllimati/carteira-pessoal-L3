"use client";

import { useId, useState } from "react";

import { BTN_PRIMARY, FIELD, LABEL } from "@/components/ui";
import * as api from "@/lib/api";
import type { TradeItem } from "@/lib/api";
import { brokerOptions } from "@/lib/brokers";
import { count } from "@/lib/plural";

/**
 * A mesma corretora em vários lançamentos de uma vez (os do filtro atual do extrato). Por
 * padrão só nos que ainda não têm nenhuma, para não apagar o que a pessoa já separou.
 */
export function BrokerBatch({
  trades,
  all,
  onSaved,
}: {
  /** Os lançamentos do filtro atual. */
  trades: TradeItem[];
  /** Todos os da carteira, para as sugestões do campo. */
  all: TradeItem[];
  onSaved: () => Promise<void> | void;
}) {
  const id = useId();
  const missing = trades.filter((trade) => !trade.institution);
  const [name, setName] = useState("");
  const [onlyMissing, setOnlyMissing] = useState(missing.length > 0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const chosen = onlyMissing ? missing : trades;

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (name.trim() === "") {
      setError("Informe a corretora, como XP, BTG Pactual ou Avenue.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api.setTradesBroker(
        chosen.map((trade) => trade.id),
        name.trim(),
      );
      await onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não foi possível salvar.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={(event) => void submit(event)} className="flex flex-col gap-4" noValidate>
      <p className="text-muted text-sm">
        Vale para {count(trades.length, "lançamento")} do filtro atual. Para escolher outros, feche
        e mude os filtros (ativo, período, tipo ou origem).
      </p>
      <label className={LABEL}>
        Corretora
        <input
          value={name}
          onChange={(event) => setName(event.target.value)}
          list={`${id}-corretoras`}
          placeholder="XP, BTG Pactual, Avenue…"
          maxLength={80}
          className={FIELD}
        />
      </label>
      <datalist id={`${id}-corretoras`}>
        {brokerOptions(all).map((option) => (
          <option key={option} value={option} />
        ))}
      </datalist>
      {missing.length > 0 && missing.length < trades.length && (
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={onlyMissing}
            onChange={(event) => setOnlyMissing(event.target.checked)}
            className="accent-brand size-4"
          />
          Só nos que estão sem corretora ({missing.length})
        </label>
      )}
      {!onlyMissing && chosen.length > missing.length && (
        <p className="bg-warn-bg text-warn-ink rounded-xl p-3 text-sm">
          Troca a corretora de {count(chosen.length - missing.length, "lançamento")} que já{" "}
          {chosen.length - missing.length === 1 ? "tem uma" : "têm uma"}.
        </p>
      )}
      <p role="status" className="text-loss text-sm empty:hidden">
        {error}
      </p>
      <button
        type="submit"
        disabled={busy || chosen.length === 0}
        className={`${BTN_PRIMARY} self-start`}
      >
        {busy ? "Salvando…" : `Definir em ${count(chosen.length, "lançamento")}`}
      </button>
    </form>
  );
}
