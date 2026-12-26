"use client";

import { useReducer, useRef, useState } from "react";

import { PercentInput } from "@/components/number-input";
import * as api from "@/lib/api";
import type { AssetClass, CustomClassRef, Position, TickerTarget } from "@/lib/api";
import { classKey, classNameOf } from "@/lib/class-key";
import { targetsError, targetsPayload } from "@/lib/classes";
import type { CurrencyCode } from "@/lib/format";
import { autoDistribute, tickerTargetRows } from "@/lib/rebalance";
import type { DistributionMode } from "@/lib/rebalance";
import { startFields, targetFieldsReducer } from "@/lib/target-fields";

import { usePortfolio } from "./portfolio-provider";
import { FIELD, PRIMARY } from "./trade-form";
import { BTN_LINK, BTN_SECONDARY } from "./ui";

/** Metas de cada ativo dentro de uma classe (somam 100%; vazio = sem meta). */
export function TickerTargetsForm({
  currency,
  assetClass,
  customClass = null,
  positions,
  targets,
  onSaved,
}: {
  currency: CurrencyCode;
  assetClass: AssetClass;
  /** Classe criada pela pessoa (`assetClass` é a base dela). */
  customClass?: CustomClassRef | null;
  positions: Position[];
  targets: TickerTarget[];
  onSaved: () => void;
}) {
  const { refresh } = usePortfolio();
  const of = { asset_class: assetClass, custom_class: customClass };
  const key = classKey(of);
  const [rows] = useState(() => tickerTargetRows(positions, targets, currency, key));
  // Campos, o que havia antes da distribuição (para "Desfazer") e o aviso dela.
  const [{ values, before, note }, dispatch] = useReducer(targetFieldsReducer, rows, startFields);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const equalButton = useRef<HTMLButtonElement>(null);
  const problem = targetsError(values);
  const empty = Object.values(values).every((text) => text.trim() === "");
  const hadTargets = rows.some((row) => row.value !== "");
  // "Pelo valor atual" só existe quando alguma posição da classe tem valor para ponderar.
  const byWeight = autoDistribute(rows, positions, currency, key, "weight");

  function distribute(mode: DistributionMode) {
    const result =
      mode === "weight" ? byWeight : autoDistribute(rows, positions, currency, key, mode);
    if (!result) return;
    dispatch({ type: "distribute", mode, result });
    setError(null);
  }

  function undo() {
    // O botão some junto com o desfazer: o foco vai para o primeiro da fila, não se perde.
    equalButton.current?.focus();
    dispatch({ type: "undo" });
  }

  async function save(event: React.FormEvent) {
    event.preventDefault();
    if (problem) return;
    setBusy(true);
    setError(null);
    try {
      await api.setTickerTargets(currency, assetClass, targetsPayload(values), customClass?.id);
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
        Quanto de {classNameOf(of)} você quer em cada ativo, em %. A soma precisa dar 100%. Ativo
        sem meta conta como 0%: o plano de aporte não coloca dinheiro nele.
      </p>
      {rows.length > 0 && (
        <div role="group" aria-labelledby="auto-distribute" className="flex flex-col gap-2">
          <span id="auto-distribute" className="text-sm font-medium">
            Distribuir automaticamente
          </span>
          <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
            <button
              ref={equalButton}
              type="button"
              onClick={() => distribute("equal")}
              disabled={busy}
              className={BTN_SECONDARY}
            >
              Dividir igualmente
            </button>
            {byWeight && (
              <button
                type="button"
                onClick={() => distribute("weight")}
                disabled={busy}
                className={BTN_SECONDARY}
              >
                Pelo valor atual
              </button>
            )}
            {before && (
              <button
                type="button"
                onClick={undo}
                disabled={busy}
                className={`${BTN_LINK} disabled:opacity-60`}
              >
                Desfazer
              </button>
            )}
          </div>
          {/* Aviso junto dos botões, fora da vista só quando não há o que dizer. */}
          <p role="status" className={note ? "text-muted text-sm" : "sr-only"}>
            {note}
          </p>
        </div>
      )}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        {rows.map((row) => (
          <label key={row.ticker} className="flex flex-col gap-1.5 text-sm font-medium">
            <span>
              {row.ticker}
              {!row.held && <span className="text-muted font-normal"> (sem posição)</span>}
            </span>
            <span className="relative">
              <PercentInput
                value={values[row.ticker] ?? ""}
                onChange={(event) =>
                  dispatch({ type: "edit", ticker: row.ticker, text: event.target.value })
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
