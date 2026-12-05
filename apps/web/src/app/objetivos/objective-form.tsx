"use client";

import { useState } from "react";

import { FIELD, LABEL, PRIMARY } from "@/components/trade-form";
import * as api from "@/lib/api";
import type { FinanceAccount, Objective, ObjectiveInput } from "@/lib/api";
import { DECIMAL_HINT, parseDecimalInput } from "@/lib/forms";

type Values = { name: string; target: string; saved: string; month: string; account: string };

function toInput(values: Values): ObjectiveInput | string {
  const name = values.name.trim();
  if (!name) return "Dê um nome ao objetivo.";
  const target = parseDecimalInput(values.target, 2);
  if (target === null || /^-|^0(\.0*)?$/.test(target))
    return `Quanto quer juntar: informe um valor maior que zero (${DECIMAL_HINT}).`;
  const saved = values.saved.trim() === "" ? "0" : parseDecimalInput(values.saved, 2);
  if (saved === null || saved.startsWith("-"))
    return `Já guardado: valor inválido (${DECIMAL_HINT}).`;
  return {
    name,
    target,
    saved,
    target_month: values.month || null,
    account_id: values.account || null,
  };
}

export function ObjectiveForm({
  objective,
  accounts,
  onSaved,
}: {
  objective?: Objective;
  accounts: FinanceAccount[];
  onSaved: () => Promise<void>;
}) {
  const [values, setValues] = useState<Values>({
    name: objective?.name ?? "",
    target: objective?.target.replace(".", ",") ?? "",
    saved: objective?.saved.replace(".", ",") ?? "",
    month: objective?.target_month ?? "",
    account: objective?.account_id ?? "",
  });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (key: keyof Values) => (event: { target: { value: string } }) =>
    setValues((current) => ({ ...current, [key]: event.target.value }));
  const choices = accounts.filter(
    (a) =>
      a.currency === "BRL" && a.kind !== "credit_card" && (!a.archived || a.id === values.account),
  );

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
      if (objective) await api.updateObjective(objective.id, input);
      else await api.createObjective(input);
      await onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não foi possível salvar.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={(event) => void submit(event)} className="flex flex-col gap-4" noValidate>
      <label className={LABEL}>
        Nome
        <input
          value={values.name}
          onChange={set("name")}
          maxLength={60}
          placeholder="Viagem de julho"
          className={FIELD}
        />
      </label>
      <div className="grid gap-4 sm:grid-cols-2">
        <label className={LABEL}>
          Quanto quer juntar (R$)
          <input
            inputMode="decimal"
            value={values.target}
            onChange={set("target")}
            className={FIELD}
          />
        </label>
        <label className={LABEL}>
          Até quando (opcional)
          <input type="month" value={values.month} onChange={set("month")} className={FIELD} />
        </label>
        <label className={LABEL}>
          Acompanhar o saldo de uma conta
          <select value={values.account} onChange={set("account")} className={FIELD}>
            <option value="">Não, informo o valor</option>
            {choices.map((a) => (
              <option key={a.id} value={a.id}>
                {a.name}
              </option>
            ))}
          </select>
        </label>
        {values.account === "" && (
          <label className={LABEL}>
            Já guardado (R$)
            <input
              inputMode="decimal"
              value={values.saved}
              onChange={set("saved")}
              className={FIELD}
            />
          </label>
        )}
      </div>
      {error && (
        <p role="alert" className="text-loss text-sm">
          {error}
        </p>
      )}
      <button type="submit" disabled={busy} className={`${PRIMARY} self-start disabled:opacity-60`}>
        {busy ? "Salvando…" : "Salvar"}
      </button>
    </form>
  );
}
