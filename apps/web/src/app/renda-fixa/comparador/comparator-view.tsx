"use client";

import { useEffect, useRef, useState } from "react";

import * as api from "@/lib/api";
import { INDEX_LABEL, type IndexKind, RATE_EXAMPLE } from "@/lib/fixed-income";
import {
  addMonths,
  compareInput,
  type CompareProduct,
  type CompareRequest,
  type CompareRow,
  curveDays,
  MAX_OPTIONS,
  PRODUCT_LABEL,
  START_ROWS,
  TERMS,
} from "@/lib/fixed-income-compare";
import { todayIso } from "@/lib/forms";
import { MoneyInput, PercentInput } from "@/components/number-input";
import { usePortfolio } from "@/components/portfolio-provider";
import { Segmented } from "@/components/segmented";
import {
  BTN_SECONDARY,
  CARD,
  CARD_TITLE,
  FIELD,
  LABEL,
  ROW_QUIET,
  SUBTITLE,
} from "@/components/ui";

import { type Answer, CompareResult } from "./compare-result";

/** Espera a pessoa parar de digitar. */
const PAUSE_MS = 400;
const SHIFTS = [
  { value: "-2", label: "−2" },
  { value: "-1", label: "−1" },
  { value: "0", label: "Como hoje" },
  { value: "1", label: "+1" },
  { value: "2", label: "+2" },
] as const;
type Shift = (typeof SHIFTS)[number]["value"];

/** "Qual rende mais depois do imposto?": CDB, letras e Tesouro no mesmo prazo. Nada é salvo. */
export function ComparatorView() {
  const { hidden, retry } = usePortfolio();
  const today = todayIso();
  const [amount, setAmount] = useState("10000");
  const [until, setUntil] = useState(() => addMonths(today, 24));
  const [rows, setRows] = useState<CompareRow[]>(START_ROWS);
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [rates, setRates] = useState<Shift>("0");
  const [inflation, setInflation] = useState<Shift>("0");
  // Sem opção ligada ao IPCA, a inflação não muda nenhuma conta.
  const usesIpca = rows.some((row) => row.kind === "ipca");
  const shift = usesIpca ? inflation : "0";
  // Mudou um campo com um pedido no ar: a resposta antiga não vale mais.
  const latest = useRef(0);
  const expire = useRef(retry);
  useEffect(() => {
    expire.current = retry;
  });

  const changeRow = (id: number, next: Partial<CompareRow>) =>
    setRows((current) => current.map((row) => (row.id === id ? { ...row, ...next } : row)));

  // A conta se refaz sozinha a cada mudança; o resultado anterior fica até o novo chegar.
  useEffect(() => {
    if (hidden) return;
    const mine = (latest.current += 1);
    const timer = setTimeout(async () => {
      const input = compareInput({ amount, until, rows }, today);
      if (typeof input === "string") {
        setBusy(false);
        setError(input);
        return;
      }
      setBusy(true);
      const request: CompareRequest = {
        ...input,
        days: curveDays(today, until),
        rates_shift: rates,
        ipca_shift: shift,
      };
      try {
        const comparison = await api.compareFixedIncome(request);
        if (mine !== latest.current) return;
        setAnswer({ rows, input, comparison, scenario: rates !== "0" || shift !== "0" });
        setError(null);
      } catch (err) {
        if (mine !== latest.current) return;
        if (err instanceof api.UnauthorizedError) {
          await expire.current(); // sessão expirada: a moldura leva ao login
          return;
        }
        setError(err instanceof Error ? err.message : "Não foi possível comparar.");
      } finally {
        if (mine === latest.current) setBusy(false);
      }
    }, PAUSE_MS);
    return () => clearTimeout(timer);
  }, [hidden, amount, until, rows, rates, shift, today]);

  if (hidden) {
    return (
      <div className={CARD}>
        <h1 className={CARD_TITLE}>Comparador de renda fixa</h1>
        <p className="text-muted text-sm">
          Escondido junto com os valores. Toque no olho no topo (&quot;Mostrar valores&quot;) para
          comparar.
        </p>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-6">
      <section aria-labelledby="comparador-titulo" className={CARD}>
        <div>
          <h1 id="comparador-titulo" className={CARD_TITLE}>
            Qual rende mais depois do imposto?
          </h1>
          <p className={SUBTITLE}>
            Uma aplicação feita hoje e resgatada inteira na data escolhida. As taxas abaixo são só
            exemplos: troque pelas que ofereceram a você. A conta se refaz sozinha e nada é salvo.
          </p>
        </div>
        <form
          onSubmit={(event) => event.preventDefault()}
          className="flex flex-col gap-5"
          noValidate
        >
          <div className="grid gap-4 sm:grid-cols-2">
            <label className={LABEL}>
              Valor a aplicar (R$)
              <MoneyInput
                value={amount}
                onChange={(event) => setAmount(event.target.value)}
                aria-describedby={error ? "comparador-erro" : undefined}
                className={FIELD}
              />
            </label>
            <label className={LABEL}>
              Data do resgate
              <input
                type="date"
                value={until}
                min={today}
                onChange={(event) => setUntil(event.target.value)}
                aria-describedby={error ? "comparador-erro" : undefined}
                className={FIELD}
              />
            </label>
          </div>
          <div role="group" aria-label="Prazo" className="flex flex-wrap gap-2">
            {TERMS.map((term) => {
              const date = addMonths(today, term.months);
              return (
                <button
                  key={term.months}
                  type="button"
                  aria-pressed={until === date}
                  onClick={() => setUntil(date)}
                  className="border-line aria-pressed:bg-brand aria-pressed:text-on-brand aria-pressed:border-brand focus-visible:outline-brand min-h-11 rounded-full border px-4 text-sm focus-visible:outline-2 sm:min-h-9"
                >
                  {term.label}
                </button>
              );
            })}
          </div>
          <div className="flex flex-col gap-4">
            {rows.map((row, index) => (
              <OptionFields
                key={row.id}
                row={row}
                position={index + 1}
                onChange={(next) => changeRow(row.id, next)}
                onRemove={
                  rows.length > 1
                    ? () => setRows((current) => current.filter((item) => item.id !== row.id))
                    : null
                }
              />
            ))}
          </div>
          <div className="flex flex-wrap gap-3">
            {rows.length < MAX_OPTIONS && (
              <button
                type="button"
                onClick={() => {
                  const id = Math.max(...rows.map((row) => row.id)) + 1;
                  setRows([...rows, { id, product: "cdb", kind: "prefixed", rate: "" }]);
                }}
                className={BTN_SECONDARY}
              >
                Adicionar opção
              </button>
            )}
          </div>
        </form>
        {error && (
          <p id="comparador-erro" role="alert" className="text-loss text-sm">
            {error}
          </p>
        )}
      </section>
      <section aria-labelledby="comparador-cenario" className={CARD}>
        <div>
          <h2 id="comparador-cenario" className={CARD_TITLE}>
            E se os juros ou a inflação mudarem?
          </h2>
          <p className={SUBTITLE}>
            Em pontos por ano, de hoje até o resgate. O prefixado não muda; o resto acompanha.
          </p>
        </div>
        <div className="flex flex-wrap gap-5">
          <Scenario name="Juros (CDI e Selic)" value={rates} onChange={setRates} />
          {usesIpca && (
            <Scenario name="Inflação (IPCA)" value={inflation} onChange={setInflation} />
          )}
        </div>
      </section>
      {/* Só o estado é anunciado: o resultado inteiro lido a cada tecla seria demais. */}
      <p role="status" className="text-muted text-sm empty:hidden">
        {busy ? "Calculando…" : ""}
      </p>
      {answer && <CompareResult {...answer} />}
    </div>
  );
}

function Scenario({
  name,
  value,
  onChange,
}: {
  name: string;
  value: Shift;
  onChange: (value: Shift) => void;
}) {
  return (
    <div className="flex flex-col gap-1.5">
      <span aria-hidden="true" className="text-sm font-medium">
        {name}
      </span>
      <Segmented label={name} options={SHIFTS} value={value} onChange={onChange} />
    </div>
  );
}

function OptionFields({
  row,
  position,
  onChange,
  onRemove,
}: {
  row: CompareRow;
  position: number;
  onChange: (next: Partial<CompareRow>) => void;
  onRemove: (() => void) | null;
}) {
  return (
    <fieldset className="border-line grid gap-3 border-t pt-4 sm:grid-cols-[2fr_2fr_1fr_auto] sm:items-end">
      <legend className="sr-only">Opção {position}</legend>
      <label className={LABEL}>
        Investimento
        <select
          value={row.product}
          onChange={(event) => onChange({ product: event.target.value as CompareProduct })}
          className={FIELD}
        >
          {Object.entries(PRODUCT_LABEL).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </label>
      <label className={LABEL}>
        Rende
        <select
          value={row.kind}
          onChange={(event) => onChange({ kind: event.target.value as IndexKind, rate: "" })}
          className={FIELD}
        >
          {Object.entries(INDEX_LABEL).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </label>
      <label className={LABEL}>
        Taxa (%)
        <PercentInput
          value={row.rate}
          placeholder={RATE_EXAMPLE[row.kind]}
          onChange={(event) => onChange({ rate: event.target.value })}
          className={FIELD}
        />
      </label>
      {onRemove && (
        <button
          type="button"
          onClick={onRemove}
          aria-label={`Remover a opção ${position}`}
          className={`${ROW_QUIET} justify-self-start sm:mb-1`}
        >
          Remover
        </button>
      )}
    </fieldset>
  );
}
