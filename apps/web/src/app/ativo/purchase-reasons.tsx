"use client";

import { useState } from "react";

import { Pulse } from "@/components/card";
import { useConfirm } from "@/components/confirm-dialog";
import { LoadError } from "@/components/load-error";
import {
  BTN_PRIMARY,
  BTN_SECONDARY,
  CARD,
  CARD_TITLE,
  FIELD,
  LABEL,
  ROW_ACTION,
  SUBTITLE,
} from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { formatDate } from "@/lib/format";
import { todayIso } from "@/lib/forms";

const MAX = 500;

/** "Por que comprei": o motivo de cada compra, com um lembrete para reler em seis meses. */
export function PurchaseReasons({ ticker, lastBuy }: { ticker: string; lastBuy: string | null }) {
  const all = useResource(api.listPurchaseReasons);
  return (
    <section aria-labelledby="por-que-comprei" className={`${CARD} min-w-0`}>
      <div>
        <h2 id="por-que-comprei" className={CARD_TITLE}>
          Por que comprei
        </h2>
        <p className={SUBTITLE}>
          Escreva o motivo na hora da compra. Em seis meses o app lembra você de reler e ver se ele
          ainda vale.
        </p>
      </div>
      {all.state.kind === "loading" && (
        <Pulse label="Carregando os motivos…" className="bg-mist h-20 rounded-xl" />
      )}
      {all.state.kind === "error" && <LoadError message={all.state.message} onRetry={all.reload} />}
      {all.state.kind === "ready" && (
        <ReasonList
          ticker={ticker}
          lastBuy={lastBuy}
          reasons={all.state.data.filter((item) => item.ticker === ticker)}
          onChanged={all.reload}
        />
      )}
    </section>
  );
}

export function ReasonList({
  ticker,
  lastBuy,
  reasons,
  onChanged,
}: {
  ticker: string;
  lastBuy: string | null;
  reasons: api.PurchaseReason[];
  onChanged: () => Promise<unknown>;
}) {
  const ask = useConfirm();
  const [writing, setWriting] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const today = todayIso();

  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await action();
      await onChanged();
      setWriting(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu certo.");
    } finally {
      setBusy(false);
    }
  }

  const remove = async (item: api.PurchaseReason) => {
    const sure = await ask("O texto é apagado de vez. A compra continua.", {
      title: "Apagar o motivo?",
      confirmLabel: "Apagar",
    });
    if (sure) await run(() => api.deletePurchaseReason(item.id));
  };

  return (
    <>
      {reasons.length > 0 && (
        <ul className="divide-line divide-y">
          {reasons.map((item) => {
            const due = item.reread_on <= today;
            return (
              <li key={item.id} className="flex flex-col gap-2 py-3 text-sm first:pt-0 last:pb-0">
                <p className="text-muted">Compra de {formatDate(item.bought_on)}</p>
                <p className="max-w-prose break-words whitespace-pre-line">{item.reason}</p>
                <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
                  <span className={due ? "text-warn-ink font-medium" : "text-muted"}>
                    {due ? "Hora de reler: ainda vale?" : `Reler em ${formatDate(item.reread_on)}`}
                  </span>
                  {due && (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void run(() => api.markReasonReread(item.id))}
                      className={ROW_ACTION}
                    >
                      Já reli
                    </button>
                  )}
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void remove(item)}
                    className={ROW_ACTION}
                  >
                    Apagar
                    <span className="sr-only">
                      {" "}
                      o motivo da compra de {formatDate(item.bought_on)}
                    </span>
                  </button>
                </div>
              </li>
            );
          })}
        </ul>
      )}
      {writing ? (
        <ReasonForm
          busy={busy}
          boughtOn={lastBuy ?? today}
          onCancel={() => setWriting(false)}
          onSave={(bought_on, reason) =>
            run(() => api.addPurchaseReason({ ticker, bought_on, reason }))
          }
        />
      ) : (
        <button
          type="button"
          onClick={() => setWriting(true)}
          className={`${BTN_SECONDARY} self-start`}
        >
          Anotar um motivo
        </button>
      )}
      <p role="alert" className="text-loss text-sm empty:hidden">
        {error ?? ""}
      </p>
    </>
  );
}

function ReasonForm({
  busy,
  boughtOn,
  onSave,
  onCancel,
}: {
  busy: boolean;
  boughtOn: string;
  onSave: (boughtOn: string, reason: string) => Promise<void>;
  onCancel: () => void;
}) {
  const [day, setDay] = useState(boughtOn);
  const [text, setText] = useState("");
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        void onSave(day, text);
      }}
      className="bg-mist flex flex-col gap-3 rounded-xl p-4"
    >
      <label className={`${LABEL} sm:max-w-56`}>
        Dia da compra
        <input
          type="date"
          required
          max={todayIso()}
          value={day}
          onChange={(event) => setDay(event.target.value)}
          className={FIELD}
        />
      </label>
      <label className={LABEL}>
        Por que comprei
        <textarea
          required
          rows={3}
          maxLength={MAX}
          value={text}
          onChange={(event) => setText(event.target.value)}
          placeholder="Ex.: paga dividendos há 10 anos e estava abaixo do meu preço teto."
          className={`${FIELD} min-h-20 resize-y`}
        />
      </label>
      <div className="flex flex-wrap gap-3">
        <button type="submit" disabled={busy || !text.trim() || !day} className={BTN_PRIMARY}>
          Salvar
        </button>
        <button type="button" onClick={onCancel} className={BTN_SECONDARY}>
          Cancelar
        </button>
      </div>
    </form>
  );
}
