"use client";

import { useState } from "react";

import { MoneyInput, PercentInput } from "@/components/number-input";
import { BTN_DANGER, BTN_PRIMARY, BTN_SECONDARY, FIELD, LABEL } from "@/components/ui";
import * as api from "@/lib/api";
import { DECIMAL_HINT, parseDecimalInput } from "@/lib/forms";

const comma = (value: string | null | undefined) => (value ?? "").replace(".", ",");

/** Cadastro do contrato: o que está no papel e, se quiser, o saldo que o banco mostra. */
export function LoanForm({
  current,
  onSaved,
  onCancel,
}: {
  current?: api.Loan;
  onSaved: () => Promise<void>;
  onCancel: () => void;
}) {
  const [form, setForm] = useState({
    name: current?.name ?? "",
    amount: comma(current?.amount),
    rate: comma(current?.rate_pct),
    period: current?.rate_period ?? "year",
    months: current ? String(current.months) : "",
    firstDue: current?.first_due ?? "",
    method: current?.method ?? "price",
    balance: comma(current?.balance_informed),
    balanceOn: current?.balance_on ?? "",
  });
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (change: Partial<typeof form>) => setForm({ ...form, ...change });

  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    setMessage(null);
    try {
      await action();
      await onSaved();
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Não deu certo.");
    } finally {
      setBusy(false);
    }
  }

  function save(event: React.FormEvent) {
    event.preventDefault();
    const amount = parseDecimalInput(form.amount, 2);
    const rate = parseDecimalInput(form.rate, 6);
    const months = Number(form.months);
    const balance = form.balance.trim() ? parseDecimalInput(form.balance, 2) : null;
    if (!form.name.trim()) return setMessage("Dê um nome à dívida (ex.: Carro).");
    if (!amount || amount.startsWith("-") || Number(amount) === 0) {
      return setMessage(`Informe o valor financiado (${DECIMAL_HINT}).`);
    }
    if (!rate || rate.startsWith("-")) return setMessage("Informe a taxa de juros (ex.: 1,5).");
    if (!Number.isInteger(months) || months < 1 || months > 480) {
      return setMessage("O número de parcelas vai de 1 a 480.");
    }
    if (!form.firstDue) return setMessage("Informe o vencimento da primeira parcela.");
    if (form.balance.trim() && (!balance || balance.startsWith("-"))) {
      return setMessage(`O saldo do banco não parece um valor (${DECIMAL_HINT}).`);
    }
    if ((balance === null) !== (form.balanceOn === "")) {
      return setMessage("Preencha o saldo do banco e a data dele, ou deixe os dois vazios.");
    }
    const body: api.LoanInput = {
      name: form.name.trim(),
      method: form.method,
      amount,
      rate_pct: rate,
      rate_period: form.period,
      months,
      first_due: form.firstDue,
      balance,
      balance_on: form.balanceOn || null,
    };
    void run(() => (current ? api.updateLoan(current.id, body) : api.createLoan(body)));
  }

  return (
    <form
      onSubmit={save}
      noValidate
      aria-label={current ? `Dívida ${current.name}` : "Nova dívida"}
      className="bg-mist flex flex-col gap-4 rounded-xl p-4"
    >
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <label className={LABEL}>
          Nome
          <input
            value={form.name}
            maxLength={80}
            onChange={(e) => set({ name: e.target.value })}
            placeholder="Ex.: Carro, casa"
            className={FIELD}
          />
        </label>
        <label className={LABEL}>
          Valor financiado (R$)
          <MoneyInput
            value={form.amount}
            onChange={(e) => set({ amount: e.target.value })}
            className={FIELD}
          />
        </label>
        <label className={LABEL}>
          Quantas parcelas no total
          <input
            inputMode="numeric"
            value={form.months}
            onChange={(e) => set({ months: e.target.value })}
            className={FIELD}
          />
        </label>
        <div className="grid grid-cols-2 gap-2">
          <label className={LABEL}>
            Juros (%)
            <PercentInput
              value={form.rate}
              onChange={(e) => set({ rate: e.target.value })}
              className={FIELD}
            />
          </label>
          <label className={LABEL}>
            Por
            <select
              value={form.period}
              onChange={(e) => set({ period: e.target.value as api.Loan["rate_period"] })}
              className={FIELD}
            >
              <option value="year">ano</option>
              <option value="month">mês</option>
            </select>
          </label>
        </div>
        <label className={LABEL}>
          Vencimento da 1ª parcela
          <input
            type="date"
            value={form.firstDue}
            onChange={(e) => set({ firstDue: e.target.value })}
            className={FIELD}
          />
        </label>
        <label className={LABEL}>
          Como é a parcela
          <select
            value={form.method}
            onChange={(e) => set({ method: e.target.value as api.Loan["method"] })}
            className={FIELD}
          >
            <option value="price">Sempre igual (Price)</option>
            <option value="sac">Cai todo mês (SAC)</option>
          </select>
        </label>
      </div>
      <details open={Boolean(current?.balance_informed)}>
        <summary className="cursor-pointer text-sm font-medium">
          O banco mostra outro saldo? (opcional)
        </summary>
        <p className="text-muted mt-2 max-w-prose text-sm">
          Seguro, TR e amortizações já feitas mudam o saldo. Informe o do banco, e o app refaz a
          conta a partir dele.
        </p>
        <div className="mt-3 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <label className={LABEL}>
            Saldo devedor (R$)
            <MoneyInput
              value={form.balance}
              onChange={(e) => set({ balance: e.target.value })}
              className={FIELD}
            />
          </label>
          <label className={LABEL}>
            Nesta data
            <input
              type="date"
              value={form.balanceOn}
              onChange={(e) => set({ balanceOn: e.target.value })}
              className={FIELD}
            />
          </label>
        </div>
      </details>
      <p role="alert" className="text-loss text-sm empty:hidden">
        {message ?? ""}
      </p>
      <div className="flex flex-wrap gap-3">
        <button type="submit" disabled={busy} className={BTN_PRIMARY}>
          {current ? "Salvar" : "Adicionar"}
        </button>
        <button type="button" onClick={onCancel} className={BTN_SECONDARY}>
          Cancelar
        </button>
        {current && (
          <button
            type="button"
            disabled={busy}
            onClick={() => {
              if (window.confirm(`Remover "${current.name}"? Não dá para desfazer.`)) {
                void run(() => api.deleteLoan(current.id));
              }
            }}
            className={`${BTN_DANGER} sm:ml-auto`}
          >
            Remover dívida
          </button>
        )}
      </div>
    </form>
  );
}
