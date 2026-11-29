"use client";

import { useState } from "react";

import * as api from "@/lib/api";
import type { IncomeInput, IncomeKind } from "@/lib/api";
import type { CurrencyCode } from "@/lib/format";
import { DECIMAL_HINT, parseDecimalInput, todayIso } from "@/lib/forms";

import { FIELD, ImportedNote, LABEL, PRIMARY, toField } from "./trade-form";

export const KIND_LABEL: Record<IncomeKind, string> = {
  dividendo: "Dividendo",
  jcp: "JCP",
  rendimento: "Rendimento (FII)",
  outro: "Outro",
};

type Values = {
  pay_date: string;
  ticker: string;
  kind: IncomeKind;
  amount: string;
  currency: CurrencyCode;
  ex_date: string;
  quantity: string;
};

function toInput(values: Values): IncomeInput | string {
  const ticker = values.ticker.trim().toUpperCase();
  if (!ticker) return "Informe o código do ativo que pagou.";
  if (!values.pay_date) return "Informe a data em que o dinheiro entrou.";
  const amount = parseDecimalInput(values.amount, 2);
  if (amount === null || /^0(\.0*)?$/.test(amount))
    return `Informe o valor recebido (${DECIMAL_HINT}).`;
  if (values.ex_date && values.ex_date > values.pay_date) {
    return "A data com não pode ser depois do pagamento.";
  }
  const quantity = values.quantity.trim() === "" ? null : parseDecimalInput(values.quantity, 10);
  if (quantity === null && values.quantity.trim() !== "") return "Quantidade inválida.";
  return {
    pay_date: values.pay_date,
    ticker,
    kind: values.kind,
    amount,
    currency: values.currency,
    ex_date: values.ex_date || null,
    quantity,
  };
}

function initialValues(event: api.IncomeEventItem | null): Values {
  return {
    pay_date: event?.pay_date ?? todayIso(),
    ticker: event?.ticker ?? "",
    kind: event?.kind ?? "dividendo",
    amount: event ? toField(event.amount) : "",
    currency: event?.currency ?? "BRL",
    ex_date: event?.ex_date ?? "",
    quantity: event?.quantity ? toField(event.quantity) : "",
  };
}

/** Registro manual de provento (o valor que de fato caiu na conta) ou correção de um
 * provento salvo, manual ou do arquivo (`event`). */
export function IncomeForm({
  event: saved = null,
  onSaved,
}: {
  event?: api.IncomeEventItem | null;
  onSaved: () => Promise<void> | void;
}) {
  const [values, setValues] = useState<Values>(() => initialValues(saved));
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (key: keyof Values) => (event: { target: { value: string } }) =>
    setValues((current) => ({ ...current, [key]: event.target.value }));

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    const input = toInput(values);
    if (typeof input === "string") {
      setError(input);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      if (saved) await api.updateIncome(saved.id, input);
      else await api.createIncome(input);
      await onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não foi possível salvar.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={(event) => void submit(event)} className="flex flex-col gap-4" noValidate>
      <div className="grid gap-4 sm:grid-cols-2">
        <label className={LABEL}>
          Ativo
          <input
            value={values.ticker}
            onChange={set("ticker")}
            placeholder="ITSA4"
            autoCapitalize="characters"
            maxLength={12}
            className={`${FIELD} uppercase`}
          />
        </label>
        <label className={LABEL}>
          Tipo
          <select value={values.kind} onChange={set("kind")} className={FIELD}>
            {(Object.keys(KIND_LABEL) as IncomeKind[]).map((kind) => (
              <option key={kind} value={kind}>
                {KIND_LABEL[kind]}
              </option>
            ))}
          </select>
        </label>
        <label className={LABEL}>
          Valor recebido
          <input
            inputMode="decimal"
            value={values.amount}
            onChange={set("amount")}
            placeholder="12,34"
            className={FIELD}
          />
        </label>
        <label className={LABEL}>
          Data do pagamento
          <input type="date" value={values.pay_date} onChange={set("pay_date")} className={FIELD} />
        </label>
        <label className={LABEL}>
          Moeda
          <select value={values.currency} onChange={set("currency")} className={FIELD}>
            <option value="BRL">Real (R$)</option>
            <option value="USD">Dólar (US$)</option>
          </select>
        </label>
      </div>
      <details className="group text-sm">
        <summary className="text-brand cursor-pointer font-medium">
          Mais detalhes (opcional)
        </summary>
        <div className="mt-3 grid gap-4 sm:grid-cols-2">
          <label className={LABEL}>
            Data com
            <input type="date" value={values.ex_date} onChange={set("ex_date")} className={FIELD} />
          </label>
          <label className={LABEL}>
            Quantidade que rendeu
            <input
              inputMode="decimal"
              value={values.quantity}
              onChange={set("quantity")}
              placeholder="100"
              className={FIELD}
            />
          </label>
        </div>
      </details>
      {saved?.source === "import" && <ImportedNote fileName={saved.import_file_name} />}
      <p role="status" className="text-loss text-sm empty:hidden">
        {error}
      </p>
      <button type="submit" disabled={busy} className={`${PRIMARY} self-start`}>
        {busy ? "Salvando…" : saved ? "Salvar alterações" : "Registrar provento"}
      </button>
    </form>
  );
}
