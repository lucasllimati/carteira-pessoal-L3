"use client";

import { useState } from "react";

import * as api from "@/lib/api";
import type { WatchItem } from "@/lib/api";
import type { CurrencyCode } from "@/lib/format";
import { DECIMAL_HINT, parseDecimalInput } from "@/lib/forms";

import { Modal } from "./modal";
import { PriceInput } from "./number-input";
import { PrioritySelect } from "./priority-select";
import { FIELD, LABEL, PRIMARY } from "./trade-form";
import { BTN_LINK, BTN_SECONDARY } from "./ui";

/** Acompanhar um ativo, na mesma janela dos outros cadastros. `editing`: muda um da lista. */
export function WatchModal({
  open,
  editing = null,
  currency = null,
  onClose,
  onSaved,
  children,
}: {
  open: boolean;
  editing?: WatchItem | null;
  currency?: CurrencyCode | null;
  onClose: () => void;
  onSaved: () => Promise<void>;
  /** O resto do cadastro do ativo aberto (classe, setor…). */
  children?: React.ReactNode;
}) {
  async function done() {
    onClose();
    await onSaved();
  }
  return (
    <Modal open={open} onClose={onClose} title={editing ? editing.ticker : "Acompanhar um ativo"}>
      <p className="text-muted text-sm">
        Para comprar no futuro ou ver se compensa. Ele aparece em cinza e não entra em nenhuma soma
        da carteira.
      </p>
      <WatchForm currency={currency} editing={editing} onCancel={onClose} onSaved={done} />
      {children}
      {editing && <StopWatching key={editing.ticker} ticker={editing.ticker} onDone={done} />}
    </Modal>
  );
}

/** Tira da lista em dois toques: o preço teto, a nota e a anotação somem junto. */
function StopWatching({ ticker, onDone }: { ticker: string; onDone: () => Promise<void> }) {
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function remove() {
    setBusy(true);
    setError(null);
    try {
      await api.removeWatchItem(ticker);
      await onDone();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não foi possível tirar da lista.");
      setBusy(false);
    }
  }
  return (
    <div className="border-line flex flex-wrap items-center gap-3 border-t pt-4 text-sm">
      {asking ? (
        <>
          <span>O preço teto, a nota e a anotação de {ticker} somem junto.</span>
          <button
            type="button"
            disabled={busy}
            onClick={() => void remove()}
            className={BTN_SECONDARY}
          >
            {busy ? "Tirando…" : "Parar mesmo assim"}
          </button>
          <button type="button" onClick={() => setAsking(false)} className={BTN_LINK}>
            Manter
          </button>
        </>
      ) : (
        <button type="button" onClick={() => setAsking(true)} className={BTN_LINK}>
          Parar de acompanhar {ticker}
        </button>
      )}
      {error && (
        <p role="alert" className="text-loss">
          {error}
        </p>
      )}
    </div>
  );
}

export function WatchForm({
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
  const [priority, setPriority] = useState(editing?.priority ?? null);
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
        priority,
        note: note.trim() || null,
      });
      setTicker("");
      setCeiling("");
      setBook("");
      setPriority(null);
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
        <label className={`${LABEL} col-span-2 sm:w-56!`}>
          Quanto quer comprar (nota)
          <PrioritySelect value={priority} onChange={setPriority} className={FIELD} />
        </label>
        <label className={`${LABEL} col-span-2 sm:w-full!`}>
          Anotação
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
      <p className="text-muted text-xs">Não coloque número de conta, agência ou CPF na anotação.</p>
      {error && (
        <p role="alert" className="text-loss text-sm">
          {error}
        </p>
      )}
    </form>
  );
}
