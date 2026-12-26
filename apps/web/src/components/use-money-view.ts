"use client";

import { useCallback, useState } from "react";

import * as api from "@/lib/api";
import { isRate } from "@/lib/decimal";
import { type CurrencyCode, formatDate } from "@/lib/format";

import { usePortfolio } from "./portfolio-provider";
import { useResource } from "./use-resource";

/** "Tudo" soma as moedas em reais; as outras mostram só o que está nela. */
export type MoneyChoice = "ALL" | CurrencyCode;

export type MoneyView = {
  /** "Tudo", com as duas moedas somadas em reais. */
  all: boolean;
  /** A moeda dos totais: BRL em "Tudo". */
  currency: CurrencyCode;
  /** Reais por dólar, só em "Tudo". */
  rate: string | null;
  /** Buscando a cotação do dólar (só quando a carteira não a trouxe). */
  pending: boolean;
  options: MoneyChoice[];
  value: MoneyChoice;
  choose: (next: MoneyChoice) => void;
  /** Como os dólares entraram na soma, ou por que "Tudo" não aparece. */
  note: string | null;
};

const NO_RATE = { rate: null, date: null };

/**
 * O filtro de moeda de uma tela (ADR 0036): "Tudo" vem escolhido e some quando só há uma
 * moeda. Sem a cotação do dólar não há como somar: ficam as moedas separadas, com o motivo.
 */
export function useMoneyView(
  currencies: readonly CurrencyCode[],
  /** Onde a escolha fica guardada, quando a tela a divide com outras. */
  saved?: readonly [MoneyChoice, (next: MoneyChoice) => void],
): MoneyView {
  const { dollar } = usePortfolio();
  const own = useState<MoneyChoice>("ALL");
  const [choice, choose] = saved ?? own;
  const both = new Set(currencies).size > 1;
  // A carteira já traz a cotação; só quem não tem dólar nela (Família) busca aqui.
  const missing = both && !dollar;
  const load = useCallback(
    () => (missing ? api.getPtax().catch(() => NO_RATE) : Promise.resolve(NO_RATE)),
    [missing],
  );
  const { state } = useResource(load);
  const fetched = state.kind === "ready" ? state.data : NO_RATE;
  const found = dollar ?? fetched;
  const rate = found.rate !== null && isRate(found.rate) ? found.rate : null;
  const all = both && rate !== null && choice === "ALL";
  const currency = all
    ? "BRL"
    : choice !== "ALL" && currencies.includes(choice)
      ? choice
      : currencies.includes("BRL")
        ? "BRL"
        : (currencies[0] ?? "BRL");
  return {
    all,
    currency,
    rate: all ? rate : null,
    pending: missing && state.kind === "loading",
    options: both ? (rate === null ? ["BRL", "USD"] : ["ALL", "BRL", "USD"]) : [...currencies],
    value: all ? "ALL" : currency,
    choose,
    note: !both
      ? null
      : all
        ? `Dólares somados em reais a ${reais(rate ?? "0")}${found.date ? ` (PTAX de ${formatDate(found.date)})` : ""}`
        : rate === null
          ? "Sem a cotação do dólar agora: veja uma moeda de cada vez."
          : null,
  };
}

const reais = (rate: string) =>
  `R$ ${Number(rate).toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 4 })}`;
