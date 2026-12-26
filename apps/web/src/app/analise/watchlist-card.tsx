"use client";

import { useCallback, useState } from "react";

import { PriceInput } from "@/components/number-input";
import { SignedPercent } from "@/components/finance";
import { LoadError } from "@/components/load-error";
import { StaleQuoteNote } from "@/components/stale-quotes";
import { FIELD, LABEL, PRIMARY } from "@/components/trade-form";
import { type Resource, useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import type { WatchItem } from "@/lib/api";
import type { CurrencyCode } from "@/lib/format";
import { formatMoney, formatPercent, isNegative } from "@/lib/format";
import { DECIMAL_HINT, parseDecimalInput } from "@/lib/forms";
import { Pulse } from "@/components/card";
import { CARD } from "@/components/ui";

import { loadWatchReports, multiplesText, watchCodes } from "./watch-multiples";

const REMOVE =
  "text-muted hover:text-loss focus-visible:outline-brand rounded-full px-2 py-1 text-xs font-semibold focus-visible:outline-2";

/**
 * Lista de acompanhamento: ativos que você ainda não tem (ou quer vigiar), com preço
 * teto opcional e uma nota. Com as cotações ligadas, mostra o preço e a distância até
 * o teto; os mesmos ativos entram em Oportunidades.
 */
export function WatchlistCard({
  state,
  reload,
  currency,
  hidden,
}: {
  state: Resource<{ quotes_requested: boolean; items: WatchItem[] }>;
  reload: () => Promise<void>;
  /** `null` = "Tudo": a pessoa escolhe a moeda de cada ativo novo. */
  currency: CurrencyCode | null;
  hidden: boolean;
}) {
  const items = state.kind === "ready" ? state.data.items : [];
  const codes = watchCodes(items).join(",");
  const reports = useResource(
    useCallback(() => loadWatchReports(codes === "" ? [] : codes.split(",")), [codes]),
  );
  return (
    <section aria-labelledby="acompanhar" className={CARD}>
      <div>
        <h2 id="acompanhar" className="font-display text-lg font-semibold">
          Acompanhar
        </h2>
        <p className="text-muted text-sm">
          Ativos para comprar no futuro ou ver se compensam. Com preço teto, eles aparecem em
          Oportunidades quando ficam abaixo dele.
        </p>
      </div>
      <AddForm currency={currency} onSaved={reload} />
      {state.kind === "loading" && (
        <Pulse label="Carregando a lista de observação…" className="bg-mist h-16 rounded-xl" />
      )}
      {state.kind === "error" && (
        <LoadError message={state.message} onRetry={reload} className="bg-mist" />
      )}
      {state.kind === "ready" && items.length === 0 && (
        <p className="text-muted text-sm">Nenhum ativo na lista ainda.</p>
      )}
      {items.length > 0 && (
        <ul className="divide-line flex flex-col divide-y" aria-label="Ativos acompanhados">
          {items.map((item) => (
            <WatchRow
              key={item.ticker}
              item={item}
              multiples={
                reports.state.kind === "ready" ? multiplesText(item, reports.state.data) : null
              }
              hidden={hidden}
              onRemoved={reload}
            />
          ))}
        </ul>
      )}
      {reports.state.kind === "error" && codes !== "" && (
        <p role="status" className="text-muted text-xs">
          O P/L e o P/VP não carregaram agora. O resto da lista está completo.
        </p>
      )}
    </section>
  );
}

function WatchRow({
  item,
  multiples,
  hidden,
  onRemoved,
}: {
  item: WatchItem;
  /** P/L e P/VP; `null` enquanto carrega ou sem número confiável. */
  multiples: string | null;
  hidden: boolean;
  onRemoved: () => Promise<void>;
}) {
  const [error, setError] = useState<string | null>(null);
  async function remove() {
    setError(null);
    try {
      await api.removeWatchItem(item.ticker);
      await onRemoved();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não foi possível remover.");
    }
  }
  return (
    <li className="flex flex-col gap-1 py-3 text-sm">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <span className="flex items-baseline gap-2">
          <span className="font-semibold">{item.ticker}</span>
          {item.note && <span className="text-muted">{item.note}</span>}
        </span>
        <span className="flex items-baseline gap-3 tabular-nums">
          {item.market_price !== null && (
            <span>
              {formatMoney(item.market_price, item.currency, hidden)}
              {item.day_change_pct !== null && (
                <span className="ml-2 text-xs">
                  <SignedPercent value={item.day_change_pct} suffix="hoje" />
                </span>
              )}
            </span>
          )}
          <button
            type="button"
            onClick={() => void remove()}
            aria-label={`Remover ${item.ticker} da lista`}
            className={REMOVE}
          >
            Remover
          </button>
        </span>
      </div>
      <p className="text-muted text-xs tabular-nums">
        {item.ceiling_price === null
          ? "Sem preço teto"
          : `Teto ${formatMoney(item.ceiling_price, item.currency, hidden)}`}
        {item.ceiling_gap_pct !== null &&
          (isNegative(item.ceiling_gap_pct)
            ? ` · ${formatPercent(item.ceiling_gap_pct.replace("-", "")).replace("+", "")} acima do teto`
            : ` · ${formatPercent(item.ceiling_gap_pct).replace("+", "")} abaixo do teto`)}
      </p>
      {multiples && <p className="text-muted text-xs tabular-nums">{multiples}</p>}
      <StaleQuoteNote quotedOn={item.quote_as_of} />
      {error && (
        <p role="alert" className="text-loss text-xs">
          {error}
        </p>
      )}
    </li>
  );
}

function AddForm({
  currency: fixed,
  onSaved,
}: {
  currency: CurrencyCode | null;
  onSaved: () => Promise<void>;
}) {
  const [picked, setPicked] = useState<CurrencyCode>("BRL");
  const currency = fixed ?? picked;
  const [ticker, setTicker] = useState("");
  const [ceiling, setCeiling] = useState("");
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function save(event: React.FormEvent) {
    event.preventDefault();
    const code = ticker.trim().toUpperCase();
    if (!code) {
      setError("Informe o código do ativo, como WEGE3.");
      return;
    }
    const price = ceiling.trim() === "" ? null : parseDecimalInput(ceiling, 8);
    if (ceiling.trim() !== "" && (price === null || /^0+(?:\.0*)?$/.test(price))) {
      setError(`Preço teto inválido; ${DECIMAL_HINT}.`);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api.saveWatchItem(code, { currency, ceiling_price: price, note: note.trim() || null });
      setTicker("");
      setCeiling("");
      setNote("");
      await onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não foi possível salvar.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={(event) => void save(event)} className="flex flex-col gap-3" noValidate>
      <div
        className={`grid gap-3 sm:items-end ${fixed === null ? "sm:grid-cols-[8rem_8rem_9rem_1fr_auto]" : "sm:grid-cols-[8rem_9rem_1fr_auto]"}`}
      >
        <label className={LABEL}>
          Código
          <input
            value={ticker}
            onChange={(event) => setTicker(event.target.value)}
            placeholder="WEGE3"
            autoCapitalize="characters"
            maxLength={12}
            className={FIELD}
          />
        </label>
        {fixed === null && (
          <label className={LABEL}>
            Moeda
            <select
              value={picked}
              onChange={(event) => setPicked(event.target.value as CurrencyCode)}
              className={FIELD}
            >
              <option value="BRL">Reais</option>
              <option value="USD">Dólares</option>
            </select>
          </label>
        )}
        <label className={LABEL}>
          Preço teto ({currency === "BRL" ? "R$" : "US$"})
          <PriceInput
            value={ceiling}
            onChange={(event) => setCeiling(event.target.value)}
            placeholder="opcional"
            className={FIELD}
          />
        </label>
        <label className={LABEL}>
          Nota
          <input
            value={note}
            onChange={(event) => setNote(event.target.value)}
            placeholder="ex.: comprar em breve"
            maxLength={120}
            className={FIELD}
          />
        </label>
        <button type="submit" disabled={busy} className={PRIMARY}>
          {busy ? "Salvando…" : "Acompanhar"}
        </button>
      </div>
      <p className="text-muted text-xs">Não coloque número de conta, agência ou CPF na nota.</p>
      {error && (
        <p role="alert" className="text-loss text-sm">
          {error}
        </p>
      )}
    </form>
  );
}
