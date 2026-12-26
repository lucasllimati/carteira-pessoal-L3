"use client";

import { useId, useState } from "react";

import { MoneyInput } from "@/components/number-input";
import { FIELD, LABEL, PRIMARY } from "@/components/trade-form";
import * as api from "@/lib/api";
import type { FinanceCategory } from "@/lib/finance";
import { DECIMAL_HINT, parseDecimalInput, todayIso } from "@/lib/forms";

export function CategoryOptions({ categories }: { categories: FinanceCategory[] }) {
  return (
    <>
      <optgroup label="Gastos">
        {categories
          .filter((c) => c.kind === "expense")
          .map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
      </optgroup>
      <optgroup label="Receitas">
        {categories
          .filter((c) => c.kind === "income")
          .map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
      </optgroup>
    </>
  );
}

/** Lançamento à mão: novo ou editado. `onSaved` recebe o id. */
export function TransactionForm({
  saved,
  initial,
  accounts,
  categories,
  onSaved,
}: {
  saved: api.FinanceTransaction | null;
  /** Um lançamento novo já preenchido (o gasto que falta para um reembolso). */
  initial?: { amount: string; posted_on: string; direction: "in" | "out" };
  accounts: api.FinanceAccount[];
  categories: FinanceCategory[];
  onSaved: (id: string) => Promise<void>;
}) {
  const [values, setValues] = useState(() => ({
    account_id: saved?.account_id ?? accounts[0]?.id ?? "",
    posted_on: saved?.posted_on ?? initial?.posted_on ?? todayIso(),
    direction: (saved ? !saved.amount.startsWith("-") : initial?.direction === "in") ? "in" : "out",
    amount: (saved ? saved.amount.replace("-", "") : (initial?.amount ?? "")).replace(".", ","),
    description: saved?.description ?? "",
    note: saved?.note ?? "",
    category_id: saved?.category_id ?? "",
  }));
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const name = useId();
  const set = (key: keyof typeof values) => (e: { target: { value: string } }) =>
    setValues((current) => ({ ...current, [key]: e.target.value }));

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    const amount = parseDecimalInput(values.amount, 2);
    if (amount === null || /^0(\.0*)?$/.test(amount)) {
      setError(`Informe o valor (${DECIMAL_HINT}).`);
      return;
    }
    if (!values.description.trim()) {
      setError("Informe uma descrição.");
      return;
    }
    const input: api.FinanceTransactionInput = {
      account_id: values.account_id,
      posted_on: values.posted_on,
      amount: values.direction === "out" ? `-${amount}` : amount,
      description: values.description.trim(),
      note: values.note.trim() || null,
      category_id: values.category_id || null,
    };
    setBusy(true);
    setError(null);
    try {
      let id = saved?.id;
      if (saved) await api.updateFinanceTransaction(saved.id, input);
      else ({ id } = await api.createFinanceTransaction(input));
      await onSaved(id ?? "");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu certo.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={(e) => void submit(e)} className="flex flex-col gap-4" noValidate>
      <fieldset className="flex flex-col gap-1.5">
        <legend className="mb-1.5 text-sm font-medium">Tipo</legend>
        <div className="bg-mist grid grid-cols-2 rounded-full p-1 text-sm font-semibold">
          {(["out", "in"] as const).map((direction) => (
            <label
              key={direction}
              className={`has-focus-visible:outline-brand cursor-pointer rounded-full px-4 py-2 text-center has-focus-visible:outline-2 ${
                values.direction === direction ? "bg-surface text-ink shadow-sm" : "text-muted"
              }`}
            >
              <input
                type="radio"
                name={name}
                value={direction}
                checked={values.direction === direction}
                onChange={set("direction")}
                className="sr-only"
              />
              {direction === "out" ? "Saída (gasto)" : "Entrada (receita)"}
            </label>
          ))}
        </div>
      </fieldset>
      <div className="grid gap-4 sm:grid-cols-2">
        <label className={LABEL}>
          Conta
          <select value={values.account_id} onChange={set("account_id")} className={FIELD}>
            {accounts.map((a) => (
              <option key={a.id} value={a.id}>
                {a.name}
              </option>
            ))}
          </select>
        </label>
        <label className={LABEL}>
          Data
          <input
            type="date"
            value={values.posted_on}
            onChange={set("posted_on")}
            className={FIELD}
          />
        </label>
        <label className={LABEL}>
          Valor
          <MoneyInput
            value={values.amount}
            onChange={set("amount")}
            placeholder="49,90"
            className={FIELD}
          />
        </label>
        <label className={LABEL}>
          Categoria
          <select value={values.category_id} onChange={set("category_id")} className={FIELD}>
            <option value="">Pelas regras (ou sem categoria)</option>
            <CategoryOptions categories={categories} />
          </select>
        </label>
        <label className={`${LABEL} sm:col-span-2`}>
          Descrição
          <input
            value={values.description}
            maxLength={200}
            onChange={set("description")}
            placeholder="Mercado do bairro"
            className={FIELD}
          />
        </label>
        <label className={`${LABEL} sm:col-span-2`}>
          Observação (opcional)
          <input value={values.note} maxLength={500} onChange={set("note")} className={FIELD} />
        </label>
      </div>
      <p role="status" className="text-loss text-sm empty:hidden">
        {error ?? ""}
      </p>
      <button type="submit" disabled={busy} className={`${PRIMARY} self-start`}>
        {busy ? "Salvando…" : saved ? "Salvar alterações" : "Adicionar lançamento"}
      </button>
    </form>
  );
}
