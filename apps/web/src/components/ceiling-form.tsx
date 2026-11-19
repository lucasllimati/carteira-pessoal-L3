"use client";

import { useState } from "react";

import * as api from "@/lib/api";
import type { Position } from "@/lib/api";
import { formatMoney } from "@/lib/format";
import { DECIMAL_HINT, parseDecimalInput } from "@/lib/forms";

import { usePortfolio } from "./portfolio-provider";
import { FIELD, LABEL, PRIMARY, toField } from "./trade-form";

const SECONDARY =
  "border-line hover:bg-mist focus-visible:outline-brand rounded-full border px-4 py-2 text-sm font-semibold focus-visible:outline-2";

/**
 * Preço teto de um ativo, na moeda dele. A sugestão Bazin só preenche o campo: quem
 * decide e salva é a pessoa.
 */
export function CeilingForm({
  position,
  hidden,
  onDone,
}: {
  position: Position;
  hidden: boolean;
  onDone: () => void;
}) {
  const { refresh } = usePortfolio();
  const [value, setValue] = useState(position.ceiling_price ? toField(position.ceiling_price) : "");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const { ticker, currency } = position;

  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await action();
      await refresh();
      onDone();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não foi possível salvar.");
    } finally {
      setBusy(false);
    }
  }

  function save(event: React.FormEvent) {
    event.preventDefault();
    const price = parseDecimalInput(value, 8);
    if (price === null || /^0+(?:\.0*)?$/.test(price)) {
      setError(`Informe o preço teto por cota; ${DECIMAL_HINT}.`);
      return;
    }
    void run(() => api.setCeiling(ticker, price));
  }

  return (
    <form onSubmit={save} className="flex flex-col gap-4" noValidate>
      <p className="text-muted text-sm">
        O máximo que você aceita pagar por cota de {ticker}. Enquanto a cotação estiver acima dele,
        o plano de aporte deixa o ativo de fora.
      </p>
      <label className={LABEL}>
        Preço teto ({currency === "BRL" ? "R$" : "US$"})
        <input
          inputMode="decimal"
          value={value}
          onChange={(event) => setValue(event.target.value)}
          placeholder="0,00"
          aria-describedby={error ? "teto-erro" : undefined}
          className={FIELD}
        />
      </label>
      {position.market_price !== null && (
        <p className="text-muted text-sm tabular-nums">
          Cotação agora: {formatMoney(position.market_price, currency, hidden)}
        </p>
      )}
      {position.bazin_ceiling !== null && (
        <div className="bg-mist/60 flex flex-wrap items-center justify-between gap-3 rounded-xl p-3 text-sm">
          <p>
            Sugestão pelo método Bazin:{" "}
            <strong className="tabular-nums">
              {formatMoney(position.bazin_ceiling, currency, hidden)}
            </strong>
            <span className="text-muted block text-xs">
              Proventos por cota dos últimos 12 meses ÷ 6% de retorno desejado.
            </span>
          </p>
          <button
            type="button"
            onClick={() => setValue(toField(position.bazin_ceiling ?? ""))}
            className={SECONDARY}
          >
            Usar sugestão
          </button>
        </div>
      )}
      {error && (
        <p id="teto-erro" role="alert" className="text-loss text-sm">
          {error}
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        <button type="submit" disabled={busy} className={PRIMARY}>
          {busy ? "Salvando…" : "Salvar preço teto"}
        </button>
        {position.ceiling_price !== null && (
          <button
            type="button"
            disabled={busy}
            onClick={() => void run(() => api.clearCeiling(ticker))}
            className={SECONDARY}
          >
            Remover preço teto
          </button>
        )}
      </div>
    </form>
  );
}
