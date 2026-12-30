"use client";

import { useState } from "react";

import { MoneyInput } from "@/components/number-input";
import { FIELD, LABEL, PRIMARY } from "@/components/trade-form";
import * as api from "@/lib/api";
import type { FinanceAccount, Holding, Objective, ObjectiveInput } from "@/lib/api";
import type { FinanceCategory } from "@/lib/finance";
import { DECIMAL_HINT, parseDecimalInput } from "@/lib/forms";

/** `source`: vazio, "conta:<id>", "caixinha:<id>" ou o que a meta segue (`follows`). */
type Values = {
  name: string;
  target: string;
  saved: string;
  month: string;
  source: string;
  ticker: string;
  category: string;
};
const FOLLOWS = ["asset", "fixed_income", "spending"] as const;
const followsOf = (source: string) => FOLLOWS.find((kind) => kind === source) ?? null;
const idOf = (source: string, kind: string) =>
  source.startsWith(`${kind}:`) ? source.slice(kind.length + 1) : null;

function toInput(values: Values): ObjectiveInput | string {
  const name = values.name.trim();
  if (!name) return "Dê um nome ao objetivo.";
  const target = parseDecimalInput(values.target, 2);
  if (target === null || /^-|^0(\.0*)?$/.test(target))
    return `Quanto quer juntar: informe um valor maior que zero (${DECIMAL_HINT}).`;
  const saved = values.saved.trim() === "" ? "0" : parseDecimalInput(values.saved, 2);
  if (saved === null || saved.startsWith("-"))
    return `Já guardado: valor inválido (${DECIMAL_HINT}).`;
  const follows = followsOf(values.source);
  const ticker = values.ticker.trim().toUpperCase();
  if (follows === "asset" && !ticker) return "Diga o código do ativo, como ITSA4.";
  if (follows === "spending" && !values.category) return "Escolha a categoria do gasto.";
  return {
    name,
    target,
    saved,
    target_month: values.month || null,
    account_id: idOf(values.source, "conta"),
    holding_id: idOf(values.source, "caixinha"),
    follows,
    ticker: follows === "asset" ? ticker : null,
    category_id: follows === "spending" ? values.category : null,
  };
}

export function ObjectiveForm({
  objective,
  start,
  accounts,
  boxes,
  categories = [],
  tickers = [],
  onSaved,
}: {
  objective?: Objective;
  /** Uma nova já com o nome e a caixinha. */
  start?: { name: string; box: string };
  accounts: FinanceAccount[];
  boxes: Holding[];
  /** As de gasto; sem elas, a meta de gasto não é oferecida. */
  categories?: FinanceCategory[];
  /** Os códigos da carteira, como sugestão. */
  tickers?: string[];
  onSaved: () => Promise<void>;
}) {
  const [values, setValues] = useState<Values>({
    name: objective?.name ?? start?.name ?? "",
    target: objective?.target.replace(".", ",") ?? "",
    saved: objective?.saved.replace(".", ",") ?? "",
    month: objective?.target_month ?? "",
    ticker: objective?.ticker ?? "",
    category: objective?.category_id ?? "",
    source: objective?.follows
      ? objective.follows
      : objective?.account_id
        ? `conta:${objective.account_id}`
        : objective?.holding_id
          ? `caixinha:${objective.holding_id}`
          : start
            ? `caixinha:${start.box}`
            : "",
  });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (key: keyof Values) => (event: { target: { value: string } }) =>
    setValues((current) => ({ ...current, [key]: event.target.value }));
  const choices = accounts.filter(
    (a) =>
      a.currency === "BRL" &&
      a.kind !== "credit_card" &&
      (!a.archived || a.id === objective?.account_id),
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
          {values.source === "spending" ? "Limite por mês (R$)" : "Quanto quer ter (R$)"}
          <MoneyInput value={values.target} onChange={set("target")} className={FIELD} />
        </label>
        <label className={LABEL}>
          Até quando (opcional)
          <input type="month" value={values.month} onChange={set("month")} className={FIELD} />
        </label>
        <label className={LABEL}>
          O que acompanhar
          <select value={values.source} onChange={set("source")} className={FIELD}>
            <option value="">Nada, eu informo o guardado</option>
            <optgroup label="Investimentos">
              <option value="asset">O valor de um ativo</option>
              <option value="fixed_income">Tudo de Renda fixa e outros</option>
            </optgroup>
            {(categories.length > 0 || values.source === "spending") && (
              <optgroup label="Gastos">
                <option value="spending">O gasto de uma categoria</option>
              </optgroup>
            )}
            {objective?.holding_id && !boxes.some((b) => b.id === objective.holding_id) && (
              <option value={`caixinha:${objective.holding_id}`}>{objective.box}</option>
            )}
            {boxes.length > 0 && (
              <optgroup label="Caixinhas">
                {boxes.map((b) => (
                  <option key={b.id} value={`caixinha:${b.id}`}>
                    {b.name}
                  </option>
                ))}
              </optgroup>
            )}
            {choices.length > 0 && (
              <optgroup label="Contas">
                {choices.map((a) => (
                  <option key={a.id} value={`conta:${a.id}`}>
                    {a.name}
                  </option>
                ))}
              </optgroup>
            )}
          </select>
        </label>
        {values.source === "asset" && (
          <label className={LABEL}>
            Código do ativo
            <input
              value={values.ticker}
              onChange={set("ticker")}
              list="objetivo-ativos"
              maxLength={12}
              placeholder="ITSA4"
              autoComplete="off"
              autoCapitalize="characters"
              className={FIELD}
            />
            <datalist id="objetivo-ativos">
              {tickers.map((ticker) => (
                <option key={ticker} value={ticker} />
              ))}
            </datalist>
          </label>
        )}
        {values.source === "spending" && (
          <label className={LABEL}>
            Categoria
            <select value={values.category} onChange={set("category")} className={FIELD}>
              <option value="">Escolha…</option>
              {categories.map((category) => (
                <option key={category.id} value={category.id}>
                  {category.name}
                </option>
              ))}
            </select>
          </label>
        )}
        {values.source === "" && (
          <label className={LABEL}>
            Já guardado (R$)
            <MoneyInput value={values.saved} onChange={set("saved")} className={FIELD} />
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
