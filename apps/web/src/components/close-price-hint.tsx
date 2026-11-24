"use client";

import { useEffect, useRef, useState } from "react";

import * as api from "@/lib/api";
import { closeLookupReady, lookupKey } from "@/lib/close-price";
import type { CurrencyCode } from "@/lib/format";
import { formatDate, formatPrice } from "@/lib/format";
import { todayIso } from "@/lib/forms";

import { usePortfolio } from "./portfolio-provider";

const WAIT_MS = 600; // espera a pessoa parar de digitar o código

type Found = { close: string; closeDate: string };
type Result =
  | { key: string; kind: "loading" }
  | { key: string; kind: "found"; found: Found }
  | { key: string; kind: "missing" }
  | { key: string; kind: "error" };

const LINK = "text-brand font-medium underline underline-offset-2";

/**
 * Fechamento do ativo na data do lançamento, para dar consistência ao preço. Com as
 * cotações ligadas busca sozinho; desligadas, só num clique em "Buscar fechamento" (só o
 * código do ativo sai do computador). Cada resultado vale para um ativo, data e moeda:
 * trocar qualquer um deles descarta o anterior. Quem decide se o campo é preenchido é o
 * formulário (`onSuggest`); `onClear` avisa que a sugestão deixou de valer.
 */
export function ClosePriceHint({
  ticker,
  date,
  currency,
  onSuggest,
  onClear,
  onUse,
}: {
  ticker: string;
  date: string;
  currency: CurrencyCode;
  onSuggest: (close: string) => void;
  onClear: () => void;
  onUse: (close: string) => void;
}) {
  const { quotes, retry } = usePortfolio();
  const [result, setResult] = useState<Result | null>(null);
  const [asked, setAsked] = useState<string | null>(null); // chave do clique em "Buscar"
  const [attempt, setAttempt] = useState(0);
  const handlers = useRef({ onSuggest, onClear, retry });
  useEffect(() => {
    handlers.current = { onSuggest, onClear, retry };
  }, [onSuggest, onClear, retry]);

  const today = todayIso();
  const ready = closeLookupReady(ticker, date, today, currency);
  const key = lookupKey(ticker, date, currency);
  const allowed = ready && (quotes || asked === key);

  useEffect(() => {
    if (!allowed) {
      handlers.current.onClear(); // outro ativo, data ou moeda: o preço sugerido sai
      return;
    }
    let live = true;
    const timer = window.setTimeout(() => {
      setResult({ key, kind: "loading" });
      api.getClose(ticker, date, currency).then(
        (answer) => {
          if (!live) return;
          if (answer.close === null || answer.close_date === null) {
            setResult({ key, kind: "missing" });
            handlers.current.onClear();
            return;
          }
          setResult({
            key,
            kind: "found",
            found: { close: answer.close, closeDate: answer.close_date },
          });
          // Compra de hoje: o pregão ainda não fechou; mostra o de ontem sem preencher.
          if (date < today) handlers.current.onSuggest(answer.close);
          else handlers.current.onClear();
        },
        async (error: unknown) => {
          if (!live) return;
          handlers.current.onClear();
          if (error instanceof api.UnauthorizedError) {
            await handlers.current.retry(); // sessão expirada: a moldura leva ao login
            return;
          }
          setResult({ key, kind: "error" });
        },
      );
    }, WAIT_MS);
    return () => {
      live = false; // resposta atrasada de outro ativo, data ou moeda não preenche nada
      window.clearTimeout(timer);
    };
  }, [allowed, key, ticker, date, currency, today, attempt]);

  const current = result !== null && result.key === key ? result : null;
  return (
    <p role="status" className="text-muted -mt-2 text-xs empty:hidden sm:col-span-2">
      {ready && !allowed && (
        <>
          Quer o preço de fechamento dessa data?{" "}
          <button type="button" onClick={() => setAsked(key)} className={LINK}>
            Buscar fechamento
          </button>{" "}
          (envia só o código do ativo).
        </>
      )}
      {allowed && current?.kind === "loading" && "Buscando o fechamento…"}
      {allowed && current?.kind === "missing" && (
        <>Sem fechamento para esse ativo até 10 dias antes da data. Informe o preço.</>
      )}
      {allowed && current?.kind === "error" && (
        <>
          Não foi possível buscar o fechamento agora.{" "}
          <button type="button" onClick={() => setAttempt((n) => n + 1)} className={LINK}>
            Tentar de novo
          </button>
        </>
      )}
      {allowed && current?.kind === "found" && (
        <FoundText
          found={current.found}
          date={date}
          today={today}
          currency={currency}
          onUse={onUse}
        />
      )}
    </p>
  );
}

function FoundText({
  found,
  date,
  today,
  currency,
  onUse,
}: {
  found: Found;
  date: string;
  today: string;
  currency: CurrencyCode;
  onUse: (close: string) => void;
}) {
  const when =
    date === today
      ? `O pregão de hoje ainda não fechou. Fechamento de ${formatDate(found.closeDate)}`
      : found.closeDate === date
        ? `Fechamento em ${formatDate(date)}`
        : `Fechamento em ${formatDate(found.closeDate)} (último pregão antes da data)`;
  return (
    <>
      {when}: {formatPrice(found.close, currency)}.{" "}
      <button type="button" onClick={() => onUse(found.close)} className={LINK}>
        Usar este preço
      </button>{" "}
      · você pode digitar outro, se comprou por um valor diferente.
    </>
  );
}
