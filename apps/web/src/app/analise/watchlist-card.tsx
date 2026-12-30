"use client";

import { useState } from "react";

import { PriceInput } from "@/components/number-input";
import { SignedPercent } from "@/components/finance";
import { LoadError } from "@/components/load-error";
import { StaleQuoteNote } from "@/components/stale-quotes";
import { FIELD, LABEL, PRIMARY } from "@/components/trade-form";
import type { Resource } from "@/components/use-resource";
import { useWatchReports } from "@/components/use-watch-reports";
import * as api from "@/lib/api";
import type { AssetPriceRanges, WatchItem } from "@/lib/api";
import { formatPriceToBook } from "@/lib/fund-report";
import type { CurrencyCode } from "@/lib/format";
import { formatMoney, formatPercent, isNegative } from "@/lib/format";
import { DECIMAL_HINT, parseDecimalInput, todayIso } from "@/lib/forms";
import { Pulse } from "@/components/card";
import { belowBook, multiplesText } from "@/lib/watch-multiples";
import { BTN_SECONDARY, CARD } from "@/components/ui";

import type { Period } from "@/lib/price-range";

import { PeriodChart } from "./period-chart";

const ROW_ACTION =
  "focus-visible:outline-brand inline-flex min-h-11 items-center rounded-full px-2 text-xs font-semibold focus-visible:outline-2 sm:min-h-8";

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
  prices,
  period,
}: {
  state: Resource<{ quotes_requested: boolean; items: WatchItem[] }>;
  reload: () => Promise<void>;
  /** `null` = "Tudo": a pessoa escolhe a moeda de cada ativo novo. */
  currency: CurrencyCode | null;
  hidden: boolean;
  period: Period;
  /** O gráfico de cada ativo; vazio enquanto não chega ou sem cotações. */
  prices: readonly AssetPriceRanges[];
}) {
  const items = state.kind === "ready" ? state.data.items : [];
  const [editing, setEditing] = useState<WatchItem | null>(null);
  const reports = useWatchReports(items);
  return (
    <section aria-labelledby="acompanhar" className={`${CARD} scroll-mt-24`}>
      <div>
        <h2 id="acompanhar" className="font-display text-lg font-semibold">
          Acompanhar
        </h2>
        <p className="text-muted text-sm">
          Ativos para comprar no futuro ou ver se compensam. Com preço teto, eles aparecem em
          Oportunidades quando ficam abaixo dele. Com P/VP máximo, você recebe um aviso na Visão
          geral.
        </p>
      </div>
      <AddForm
        key={editing?.ticker ?? "novo"}
        currency={currency}
        editing={editing}
        onCancel={() => setEditing(null)}
        onSaved={async () => {
          setEditing(null);
          await reload();
        }}
      />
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
              price={prices.find((p) => p.ticker === item.ticker)}
              period={period}
              multiples={
                reports.state.kind === "ready" ? multiplesText(item, reports.state.data) : null
              }
              cheap={
                reports.state.kind === "ready" && belowBook(item, reports.state.data, todayIso())
              }
              hidden={hidden}
              onEdit={() => setEditing(item)}
              onRemoved={reload}
            />
          ))}
        </ul>
      )}
      {reports.state.kind === "error" && reports.asked && (
        <p role="status" className="text-muted text-xs">
          O P/L e o P/VP não carregaram agora. O resto da lista está completo.
        </p>
      )}
    </section>
  );
}

function WatchRow({
  item,
  price,
  period,
  multiples,
  cheap,
  hidden,
  onEdit,
  onRemoved,
}: {
  item: WatchItem;
  price: AssetPriceRanges | undefined;
  period: Period;
  /** P/L e P/VP; `null` enquanto carrega ou sem número confiável. */
  multiples: string | null;
  /** No P/VP máximo que a pessoa definiu, ou abaixo. */
  cheap: boolean;
  hidden: boolean;
  onEdit: () => void;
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
            onClick={onEdit}
            aria-label={`Editar ${item.ticker} da lista`}
            className={`${ROW_ACTION} text-brand`}
          >
            Editar
          </button>
          <button
            type="button"
            onClick={() => void remove()}
            aria-label={`Remover ${item.ticker} da lista`}
            className={`${ROW_ACTION} text-muted hover:text-loss`}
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
      {(multiples || item.max_price_to_book !== null) && (
        <p className="text-muted flex flex-wrap items-center gap-x-2 text-xs tabular-nums">
          {multiples && <span>{multiples}</span>}
          {item.max_price_to_book !== null && (
            <span>P/VP máximo {formatPriceToBook(Number(item.max_price_to_book))}</span>
          )}
          {cheap && (
            <span className="bg-brand/10 text-brand rounded-full px-2 py-0.5 font-semibold">
              no seu P/VP
            </span>
          )}
        </p>
      )}
      <PeriodChart item={price} period={period} />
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
  currency: given,
  editing,
  onCancel,
  onSaved,
}: {
  currency: CurrencyCode | null;
  /** O ativo da lista que a pessoa abriu para mudar; `null` = um novo. */
  editing: WatchItem | null;
  onCancel: () => void;
  onSaved: () => Promise<void>;
}) {
  const fixed = editing?.currency ?? given;
  const [picked, setPicked] = useState<CurrencyCode>("BRL");
  const currency = fixed ?? picked;
  const [ticker, setTicker] = useState(editing?.ticker ?? "");
  const [ceiling, setCeiling] = useState((editing?.ceiling_price ?? "").replace(".", ","));
  const [book, setBook] = useState((editing?.max_price_to_book ?? "").replace(".", ","));
  const [note, setNote] = useState(editing?.note ?? "");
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
    const maxBook = book.trim() === "" ? null : parseDecimalInput(book, 2);
    if (
      book.trim() !== "" &&
      (maxBook === null || Number(maxBook) <= 0 || Number(maxBook) >= 1000)
    ) {
      setError("P/VP máximo inválido; use um número como 0,95.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api.saveWatchItem(code, {
        currency,
        ceiling_price: price,
        max_price_to_book: currency === "BRL" ? maxBook : null,
        note: note.trim() || null,
      });
      setTicker("");
      setCeiling("");
      setBook("");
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
      <div className="grid grid-cols-2 gap-3 sm:flex sm:flex-wrap sm:items-end [&>label]:min-w-0 sm:[&>label]:w-32">
        <label className={LABEL}>
          Código
          <input
            value={ticker}
            onChange={(event) => setTicker(event.target.value)}
            placeholder="WEGE3"
            autoCapitalize="characters"
            maxLength={12}
            readOnly={editing !== null}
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
        {currency === "BRL" && (
          <label className={LABEL}>
            P/VP máximo
            <PriceInput
              value={book}
              onChange={(event) => setBook(event.target.value)}
              placeholder="ex.: 0,95"
              maxLength={6}
              className={FIELD}
            />
          </label>
        )}
        <label className={`${LABEL} col-span-2 sm:w-auto! sm:flex-1`}>
          Nota
          <input
            value={note}
            onChange={(event) => setNote(event.target.value)}
            placeholder="ex.: comprar em breve"
            maxLength={120}
            className={FIELD}
          />
        </label>
        <button type="submit" disabled={busy} className={`${PRIMARY} col-span-2`}>
          {busy ? "Salvando…" : editing ? `Salvar ${editing.ticker}` : "Acompanhar"}
        </button>
        {editing && (
          <button type="button" onClick={onCancel} className={`${BTN_SECONDARY} col-span-2`}>
            Cancelar
          </button>
        )}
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
