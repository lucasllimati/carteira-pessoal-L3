"use client";

import { useEffect, useRef, useState } from "react";

import * as api from "@/lib/api";
import type { CloseSuggestion } from "@/lib/api";
import { closeLookupReady } from "@/lib/close-price";
import type { CurrencyCode } from "@/lib/format";
import { formatDate, formatMoney } from "@/lib/format";
import { todayIso } from "@/lib/forms";

import { usePortfolio } from "./portfolio-provider";

const WAIT_MS = 450; // espera a pessoa parar de digitar o código

type State =
  | { kind: "idle" }
  | { kind: "loading" }
  | { kind: "found"; suggestion: CloseSuggestion & { close: string; close_date: string } }
  | { kind: "missing"; cacheOnly: boolean }
  | { kind: "error" };

/**
 * Fechamento do ativo na data do lançamento, para dar consistência ao preço. Com as
 * cotações ligadas, busca sozinho; desligadas, usa só o que o servidor já tem e oferece
 * "Buscar fechamento" (só o código do ativo sai do computador). `onSuggest` recebe o
 * preço; quem decide se preenche o campo é o formulário (o que a pessoa digitou fica).
 */
export function ClosePriceHint({
  ticker,
  date,
  currency,
  onSuggest,
  onUse,
}: {
  ticker: string;
  date: string;
  currency: CurrencyCode;
  onSuggest: (close: string) => void;
  onUse: (close: string) => void;
}) {
  const { quotes } = usePortfolio();
  const [state, setState] = useState<State>({ kind: "idle" });
  const [fetchNow, setFetchNow] = useState(0);
  const latest = useRef(0);
  const suggest = useRef(onSuggest);
  useEffect(() => {
    suggest.current = onSuggest; // a busca usa sempre a versão mais nova, sem refazer o pedido
  }, [onSuggest]);
  const ready = closeLookupReady(ticker, date, todayIso());

  useEffect(() => {
    if (!ready) return;
    const request = ++latest.current;
    const fetch = quotes || fetchNow > 0;
    const timer = window.setTimeout(() => {
      setState({ kind: "loading" });
      api.getClose(ticker, date, currency, fetch).then(
        (result) => {
          if (request !== latest.current) return;
          if (result.close === null || result.close_date === null) {
            setState({ kind: "missing", cacheOnly: !fetch });
            return;
          }
          const suggestion = { ...result, close: result.close, close_date: result.close_date };
          setState({ kind: "found", suggestion });
          suggest.current(result.close);
        },
        () => {
          if (request === latest.current) setState({ kind: "error" });
        },
      );
    }, WAIT_MS);
    return () => window.clearTimeout(timer);
  }, [ready, ticker, date, currency, quotes, fetchNow]);

  if (!ready || state.kind === "idle") return null;
  return (
    <p role="status" className="text-muted -mt-2 text-xs sm:col-span-2">
      {state.kind === "loading" && "Buscando o fechamento…"}
      {state.kind === "error" && "Não foi possível buscar o fechamento agora. Informe o preço."}
      {state.kind === "missing" &&
        (state.cacheOnly ? (
          <>
            Sem o fechamento guardado para essa data.{" "}
            <button
              type="button"
              onClick={() => setFetchNow((n) => n + 1)}
              className="text-brand font-medium underline underline-offset-2"
            >
              Buscar fechamento
            </button>{" "}
            (envia só o código do ativo).
          </>
        ) : (
          "Sem fechamento para esse ativo até 10 dias antes da data. Informe o preço."
        ))}
      {state.kind === "found" && (
        <>
          Fechamento
          {state.suggestion.close_date === date
            ? ` em ${formatDate(date)}`
            : ` em ${formatDate(state.suggestion.close_date)} (último pregão antes da data)`}
          : {formatMoney(state.suggestion.close, currency)}.{" "}
          <button
            type="button"
            onClick={() => onUse(state.suggestion.close)}
            className="text-brand font-medium underline underline-offset-2"
          >
            Usar este preço
          </button>{" "}
          · você pode digitar outro, se comprou por um valor diferente.
        </>
      )}
    </p>
  );
}
