"use client";

import { useState } from "react";

import { MoneyInput, QuantityInput } from "@/components/number-input";
import { FIELD, LABEL, PRIMARY, toField } from "@/components/trade-form";
import * as api from "@/lib/api";
import type { AssetGoalKind, MagicAsset } from "@/lib/api";
import type { CurrencyCode } from "@/lib/format";
import { formatMoney, formatQuantity } from "@/lib/format";
import { MAX_STEPS, parseSteps } from "@/lib/magic";
import { BTN_SECONDARY } from "@/components/ui";

const CURRENCY_NAME: Record<CurrencyCode, string> = { BRL: "reais", USD: "dólares" };

/** Meta em etapas para um ativo (com o que ele já tem) ou para vários de uma vez. */
export function GoalForm({
  assets,
  currency,
  onDone,
}: {
  assets: MagicAsset[];
  /** `null` = ativos das duas moedas: o valor vale na moeda de cada um. */
  currency: CurrencyCode | null;
  onDone: () => Promise<void>;
}) {
  const single = assets.length === 1 ? assets[0] : undefined;
  const [kind, setKind] = useState<AssetGoalKind>(single?.goal?.kind ?? "quantity");
  const [fields, setFields] = useState<string[]>(
    single?.goal ? single.goal.steps.map((step) => toField(step.target)) : [""],
  );
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const tickers = assets.map((a) => a.ticker);
  const withGoal = assets.filter((a) => a.goal !== null).length;
  const read = parseSteps(kind, fields);
  const show = (value: string) =>
    kind === "value" ? formatMoney(value, currency ?? "BRL") : formatQuantity(value);

  async function send(steps: string[]) {
    setBusy(true);
    setError(null);
    try {
      await api.setAssetGoals(tickers, kind, steps);
      await onDone();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não foi possível salvar.");
      setBusy(false);
    }
  }

  function save(event: React.FormEvent) {
    event.preventDefault();
    if ("error" in read) {
      setError(read.error);
      return;
    }
    void send(read.steps);
  }

  const Field = kind === "value" ? MoneyInput : QuantityInput;
  const change = (index: number, value: string) =>
    setFields((current) => current.map((field, i) => (i === index ? value : field)));

  return (
    <form onSubmit={save} className="flex flex-col gap-4" noValidate>
      {!single && (
        <p className="text-muted text-sm">
          Vale para {tickers.join(", ")}.
          {withGoal > 0 && ` ${withGoal} já ${withGoal === 1 ? "tem" : "têm"} meta: será trocada.`}
        </p>
      )}
      <fieldset className="flex flex-col gap-2 text-sm">
        <legend className="mb-2 font-medium">A meta é por</legend>
        {(
          [
            ["quantity", "Quantidade de cotas", "ex.: 50, 150 ou 1.000"],
            [
              "value",
              currency ? `Valor em ${CURRENCY_NAME[currency]}` : "Valor na moeda de cada ativo",
              "comparado com o valor de mercado",
            ],
          ] as const
        ).map(([value, label, hint]) => (
          <label key={value} className="flex items-start gap-2.5">
            <input
              type="radio"
              name="kind"
              checked={kind === value}
              onChange={() => setKind(value)}
              className="accent-brand mt-0.5 size-4"
            />
            <span>
              {label} <span className="text-muted">({hint})</span>
            </span>
          </label>
        ))}
      </fieldset>

      <div className="flex flex-col gap-2">
        {fields.map((field, index) => (
          <div key={index} className="flex items-end gap-2">
            <label className={`${LABEL} flex-1`}>
              {fields.length === 1 ? "Meta" : `Etapa ${index + 1}`}
              <Field
                value={field}
                onChange={(event) => change(index, event.target.value)}
                placeholder={kind === "value" ? "5.000" : "100"}
                className={FIELD}
              />
            </label>
            {fields.length > 1 && (
              <button
                type="button"
                onClick={() => setFields((current) => current.filter((_, i) => i !== index))}
                aria-label={`Remover etapa ${index + 1}`}
                className={BTN_SECONDARY}
              >
                Remover
              </button>
            )}
          </div>
        ))}
        {fields.length < MAX_STEPS && (
          <button
            type="button"
            onClick={() => setFields((current) => [...current, ""])}
            className={`${BTN_SECONDARY} self-start`}
          >
            Adicionar próxima etapa
          </button>
        )}
        <p className="text-muted text-sm" aria-live="polite">
          {"steps" in read
            ? `Fica assim: ${read.steps.map(show).join(" → ")}`
            : "Com várias etapas, a próxima passa a valer quando a anterior é alcançada."}
        </p>
      </div>

      {error && (
        <p role="alert" className="text-loss text-sm">
          {error}
        </p>
      )}
      <div className="flex flex-wrap justify-between gap-3">
        {withGoal > 0 ? (
          <button
            type="button"
            disabled={busy}
            onClick={() => void send([])}
            className={BTN_SECONDARY}
          >
            Usar a meta automática
          </button>
        ) : (
          <span />
        )}
        <button type="submit" disabled={busy} className={PRIMARY}>
          {busy ? "Salvando…" : "Salvar meta"}
        </button>
      </div>
    </form>
  );
}
