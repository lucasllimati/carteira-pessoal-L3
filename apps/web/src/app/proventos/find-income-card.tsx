"use client";

import { useState } from "react";

import { KIND_LABEL } from "@/components/income-form";
import { MoneyInput } from "@/components/number-input";
import { BTN_LINK, BTN_PRIMARY, FIELD, LABEL } from "@/components/ui";
import type { IncomeEventItem } from "@/lib/api";
import { findIncome, type IncomeMatch } from "@/lib/find-income";
import { type CurrencyCode, formatDate, formatMoney, formatQuantity } from "@/lib/format";
import { DECIMAL_HINT, parseDecimalInput, todayIso } from "@/lib/forms";
import { count } from "@/lib/plural";

type Deposit = { day: string; amount: string; currency: CurrencyCode };

/**
 * "De qual ativo é este dinheiro?": a data e o valor do depósito contra os proventos da
 * carteira (lançados e estimados). A conta é feita aqui; nada é enviado.
 */
export function FindIncome({
  events,
  hidden,
  onRecord,
  onSearch,
}: {
  events: IncomeEventItem[];
  hidden: boolean;
  /** Lança o estimado como reembolso de ação alugada, já preenchido. */
  onRecord: (event: IncomeEventItem, deposit: Deposit) => void;
  onSearch: () => void;
}) {
  const [day, setDay] = useState(todayIso());
  const [amount, setAmount] = useState("");
  const [currency, setCurrency] = useState<CurrencyCode>("BRL");
  const [asked, setAsked] = useState<Deposit | null>(null);
  const [error, setError] = useState<string | null>(null);

  function submit(event: React.FormEvent) {
    event.preventDefault();
    const value = parseDecimalInput(amount, 2);
    if (!day) return setError("Informe o dia em que o dinheiro caiu.");
    if (value === null || Number(value) === 0) {
      return setError(`Informe o valor que caiu (${DECIMAL_HINT}).`);
    }
    setError(null);
    setAsked({ day, amount: value, currency });
  }

  return (
    <details className="bg-surface rounded-2xl p-5 sm:p-6">
      <summary className="font-display cursor-pointer text-lg font-semibold">
        De qual ativo é este dinheiro?
      </summary>
      <p className="text-muted mt-3 mb-4 max-w-prose text-sm">
        Para o depósito com uma descrição que não diz o ativo. Acontece com ação alugada: quem a
        pegou emprestada recebe o provento e repassa a você, já sem o imposto, como reembolso.
      </p>
      <form onSubmit={submit} noValidate className="flex flex-wrap items-end gap-3">
        <label className={LABEL}>
          Dia em que caiu
          <input
            type="date"
            value={day}
            onChange={(event) => setDay(event.target.value)}
            className={FIELD}
          />
        </label>
        <label className={LABEL}>
          Valor
          <MoneyInput
            value={amount}
            onChange={(event) => setAmount(event.target.value)}
            placeholder="123,45"
            className={FIELD}
          />
        </label>
        <label className={LABEL}>
          Moeda
          <select
            value={currency}
            onChange={(event) => setCurrency(event.target.value as CurrencyCode)}
            className={FIELD}
          >
            <option value="BRL">Real (R$)</option>
            <option value="USD">Dólar (US$)</option>
          </select>
        </label>
        <button type="submit" className={BTN_PRIMARY}>
          Procurar
        </button>
      </form>
      <p role="alert" className="text-loss mt-2 text-sm empty:hidden">
        {error}
      </p>
      <div role="status" className="mt-4 empty:mt-0">
        {asked && (
          <FoundIncome
            matches={findIncome(events, asked)}
            hidden={hidden}
            onRecord={(event) => onRecord(event, asked)}
            onSearch={onSearch}
          />
        )}
      </div>
    </details>
  );
}

/** O que cada achado quer dizer, em palavras. */
function reason({ event, kind, shares }: IncomeMatch, hidden: boolean): string {
  if (kind === "net") return "Mesmo valor";
  if (kind === "gross") return "Mesmo valor, antes do imposto";
  if (kind === "close") return "Valor parecido";
  const total = formatQuantity(event.quantity ?? "0", hidden);
  return `Equivale a ${formatQuantity(String(shares), hidden)} das suas ${total}: pode ser só a parte alugada`;
}

export function FoundIncome({
  matches,
  hidden,
  onRecord,
  onSearch,
}: {
  matches: IncomeMatch[];
  hidden: boolean;
  onRecord: (event: IncomeEventItem) => void;
  onSearch: () => void;
}) {
  if (matches.length === 0) {
    return (
      <div className="bg-mist flex flex-col items-start gap-2 rounded-xl p-4 text-sm">
        <p>
          Nenhum provento seu combina com esse valor até 5 dias antes ou depois. Se ainda não buscou
          os proventos desse período, busque e procure de novo. Pode também ser a remuneração do
          aluguel, que fica em Aluguel de ações.
        </p>
        <button type="button" onClick={onSearch} className={BTN_LINK}>
          Buscar proventos
        </button>
      </div>
    );
  }
  return (
    <>
      <p className="mb-2 text-sm font-medium">
        {matches.length === 1 ? "Um provento combina" : `${matches.length} proventos combinam`}
      </p>
      <ul className="divide-line divide-y">
        {matches.map((match) => {
          const { event, days } = match;
          return (
            <li key={event.id} className="flex flex-wrap items-center gap-x-4 gap-y-1 py-3 text-sm">
              <div className="min-w-0 flex-1 basis-56">
                <p className="text-base font-semibold">
                  {event.ticker}{" "}
                  <span className="text-muted text-sm font-normal">{KIND_LABEL[event.kind]}</span>
                </p>
                <p>{reason(match, hidden)}</p>
                <p className="text-muted tabular-nums">
                  {formatMoney(event.amount, event.currency, hidden)} em{" "}
                  {formatDate(event.pay_date)}
                  {days === 0 ? ", no mesmo dia" : `, ${count(days, "dia")} de diferença`}
                  {event.source === "auto" ? " (estimado)" : " (já lançado)"}
                </p>
              </div>
              {event.source === "auto" && event.currency === "BRL" && match.kind !== "part" && (
                <button
                  type="button"
                  onClick={() => onRecord(event)}
                  aria-label={`Lançar como reembolso de ${event.ticker}`}
                  className={BTN_LINK}
                >
                  Lançar como reembolso
                </button>
              )}
              {event.source === "auto" && match.kind === "part" && (
                <p className="text-muted basis-full text-xs">
                  Para lançar, registre as duas partes à mão: a que a empresa pagou e a do
                  reembolso. Elas tomam o lugar do estimado.
                </p>
              )}
            </li>
          );
        })}
      </ul>
      <p className="text-muted mt-2 text-xs">
        É uma comparação de data e valor: confira antes de lançar.
      </p>
    </>
  );
}
