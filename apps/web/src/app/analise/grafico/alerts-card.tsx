"use client";

import { useState } from "react";

import { useConfirm } from "@/components/confirm-dialog";
import { MoneyInput } from "@/components/number-input";
import { BTN_PRIMARY, CARD, CARD_TITLE, FIELD, LABEL, ROW_QUIET, SUBTITLE } from "@/components/ui";
import * as api from "@/lib/api";
import { formatClose, formatDate, toChartNumber } from "@/lib/format";
import { DECIMAL_HINT, parseDecimalInput } from "@/lib/forms";
import { alertText, type Followed, likelyDirection, tickerLabel } from "@/lib/technicals";

/** Cria o alerta do ativo escolhido e lista os de todos, com os que chegaram primeiro. */
export function AlertsCard({
  asset,
  alerts,
  reload,
}: {
  asset: Followed;
  alerts: api.PriceAlert[];
  reload: () => Promise<void>;
}) {
  const ask = useConfirm();
  const [price, setPrice] = useState("");
  /** Vazio = segue o preço digitado. */
  const [chosen, setChosen] = useState<api.AlertDirection | "">("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const typed = parseDecimalInput(price, 2);
  const direction =
    chosen ||
    (typed !== null && asset.price !== null
      ? likelyDirection(Number(typed), toChartNumber(asset.price))
      : "down");

  const run = async (action: () => Promise<void>) => {
    setBusy(true);
    setError("");
    try {
      await action();
      await reload();
      return true;
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Não deu certo.");
      return false;
    } finally {
      setBusy(false);
    }
  };
  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (typed === null || Number(typed) === 0)
      return setError(`Informe o preço (${DECIMAL_HINT}).`);
    const saved = await run(() =>
      api.addPriceAlert({
        ticker: asset.ticker,
        currency: asset.currency,
        direction,
        price: typed,
      }),
    );
    if (saved) {
      setPrice("");
      setChosen("");
    }
  }
  const remove = async (alert: api.PriceAlert) => {
    const sure = await ask(`${tickerLabel(alert.ticker)}, ${alertText(alert)}.`, {
      title: "Excluir este alerta?",
      confirmLabel: "Excluir",
    });
    if (sure) await run(() => api.deletePriceAlert(alert.id));
  };

  return (
    <section aria-labelledby="alertas" className={`${CARD} min-w-0`}>
      <div>
        <h2 id="alertas" className={CARD_TITLE}>
          Alertas de preço
        </h2>
        <p className={SUBTITLE}>
          Aparecem na Visão geral quando o preço chega. No celular, com os avisos de preço ligados
          em Conta, a conferência é uma vez por dia.
        </p>
      </div>
      <form
        onSubmit={(event) => void submit(event)}
        noValidate
        aria-label={`Novo alerta de ${tickerLabel(asset.ticker)}`}
        className="flex flex-wrap items-end gap-3"
      >
        <label className={`${LABEL} w-full sm:w-48`}>
          Avisar quando {tickerLabel(asset.ticker)}
          <select
            value={direction}
            onChange={(event) => setChosen(event.target.value as api.AlertDirection)}
            className={FIELD}
          >
            <option value="down">cair até</option>
            <option value="up">subir até</option>
          </select>
        </label>
        <label className={`${LABEL} w-full sm:w-40`}>
          Preço ({asset.currency === "BRL" ? "R$" : "US$"})
          <MoneyInput
            value={price}
            onChange={(event) => setPrice(event.target.value)}
            className={FIELD}
          />
        </label>
        <button type="submit" disabled={busy} className={BTN_PRIMARY}>
          Criar alerta
        </button>
      </form>
      <p role="alert" className="text-loss text-sm empty:hidden">
        {error}
      </p>
      {alerts.length === 0 ? (
        <p className="text-muted text-sm">Nenhum alerta ainda.</p>
      ) : (
        <ul className="divide-line divide-y text-sm">
          {alerts.map((alert) => (
            <li
              key={alert.id}
              className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 py-2"
            >
              <span>
                <span className="font-semibold">{tickerLabel(alert.ticker)}</span>{" "}
                {alertText(alert)}
                {alert.price_now !== null && (
                  <span className="text-muted">
                    {" "}
                    · agora {formatClose(alert.price_now, alert.currency)}
                  </span>
                )}
              </span>
              <span className="flex items-center gap-3">
                {alert.reached_on && (
                  <span className="bg-accent text-on-accent rounded-full px-2.5 py-0.5 text-xs font-semibold">
                    Chegou em {formatDate(alert.reached_on)}
                  </span>
                )}
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void remove(alert)}
                  aria-label={`Excluir o alerta de ${tickerLabel(alert.ticker)}: ${alertText(alert)}`}
                  className={ROW_QUIET}
                >
                  Excluir
                </button>
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
