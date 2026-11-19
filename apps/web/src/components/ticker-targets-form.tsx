"use client";

import { useState } from "react";

import * as api from "@/lib/api";
import type { AssetClass, Position, TickerTarget } from "@/lib/api";
import { CLASS_LABEL, targetsError, targetsPayload } from "@/lib/classes";
import type { CurrencyCode } from "@/lib/format";
import { tickerTargetRows } from "@/lib/rebalance";

import { usePortfolio } from "./portfolio-provider";
import { FIELD, PRIMARY } from "./trade-form";

/** Metas de cada ativo dentro de uma classe (somam 100%; vazio = sem meta). */
export function TickerTargetsForm({
  currency,
  assetClass,
  positions,
  targets,
  onSaved,
}: {
  currency: CurrencyCode;
  assetClass: AssetClass;
  positions: Position[];
  targets: TickerTarget[];
  onSaved: () => void;
}) {
  const { refresh } = usePortfolio();
  const [rows] = useState(() => tickerTargetRows(positions, targets, currency, assetClass));
  const [values, setValues] = useState<Record<string, string>>(() =>
    Object.fromEntries(rows.map((row) => [row.ticker, row.value])),
  );
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const problem = targetsError(values);
  const empty = Object.values(values).every((text) => text.trim() === "");
  const hadTargets = rows.some((row) => row.value !== "");

  async function save(event: React.FormEvent) {
    event.preventDefault();
    if (problem) return;
    setBusy(true);
    setError(null);
    try {
      await api.setTickerTargets(currency, assetClass, targetsPayload(values));
      await refresh();
      onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não foi possível salvar.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={(event) => void save(event)} className="flex flex-col gap-4" noValidate>
      <p className="text-muted text-sm">
        Quanto de {CLASS_LABEL[assetClass]} você quer em cada ativo, em %. A soma precisa dar 100%.
        Ativo sem meta conta como 0%: o plano de aporte não coloca dinheiro nele.
      </p>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        {rows.map((row) => (
          <label key={row.ticker} className="flex flex-col gap-1.5 text-sm font-medium">
            <span>
              {row.ticker}
              {!row.held && <span className="text-muted font-normal"> (sem posição)</span>}
            </span>
            <span className="relative">
              <input
                inputMode="decimal"
                value={values[row.ticker] ?? ""}
                onChange={(event) =>
                  setValues((current) => ({ ...current, [row.ticker]: event.target.value }))
                }
                className={`${FIELD} pr-8`}
              />
              <span
                aria-hidden="true"
                className="text-muted absolute top-1/2 right-3 -translate-y-1/2 text-sm"
              >
                %
              </span>
            </span>
          </label>
        ))}
      </div>
      <p role="status" className={`text-sm ${problem ? "text-accent-ink" : "text-brand"}`}>
        {problem ??
          (empty
            ? hadTargets
              ? "Sem metas: salvar apaga as metas desta classe."
              : "Preencha a meta de pelo menos um ativo."
            : "Soma 100%. Pronto para salvar.")}
      </p>
      {error && (
        <p role="alert" className="text-loss text-sm">
          {error}
        </p>
      )}
      <button
        type="submit"
        disabled={busy || problem !== null || (empty && !hadTargets)}
        className={`${PRIMARY} self-start`}
      >
        {busy ? "Salvando…" : "Salvar metas"}
      </button>
    </form>
  );
}
