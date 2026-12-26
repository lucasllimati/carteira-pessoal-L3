"use client";

import { useId, useState } from "react";

import { MoneyInput } from "@/components/number-input";
import { BTN_PRIMARY, BTN_SECONDARY, FIELD, LABEL } from "@/components/ui";
import { addDays } from "@/lib/agenda";
import type { Receivable, ReceivableInput } from "@/lib/api";
import { DECIMAL_HINT, parseDecimalInput, todayIso } from "@/lib/forms";

/** Quem deve, quanto e quando lembrar. Num gasto dividido, o valor é o que falta dele. */
export function ReceivableForm({
  current,
  fromExpense,
  busy,
  onSave,
  onCancel,
}: {
  current: Receivable | null;
  fromExpense: boolean;
  busy: boolean;
  onSave: (body: ReceivableInput) => void;
  onCancel: () => void;
}) {
  const key = useId();
  const [who, setWho] = useState(current?.who ?? "");
  const [note, setNote] = useState(current?.note ?? "");
  const [amount, setAmount] = useState(
    fromExpense ? "" : (current?.amount.replace(".", ",") ?? ""),
  );
  const [day, setDay] = useState(current?.remind_on ?? addDays(todayIso(), 7));
  const [monthly, setMonthly] = useState(current?.monthly ?? false);
  const [error, setError] = useState<string | null>(null);

  function submit(event: React.FormEvent) {
    event.preventDefault();
    const value = fromExpense ? null : parseDecimalInput(amount, 2);
    if (!who.trim()) return setError("Diga quem te deve.");
    if (!fromExpense && (value === null || value.startsWith("-") || /^0(\.0*)?$/.test(value)))
      return setError(`Informe quanto falta receber (${DECIMAL_HINT}).`);
    if (!day) return setError("Escolha o dia do lembrete.");
    setError(null);
    onSave({
      who: who.trim(),
      note: note.trim() || null,
      amount: value,
      remind_on: day,
      monthly: !fromExpense && monthly,
    });
  }

  return (
    <form onSubmit={submit} noValidate className="bg-mist flex flex-col gap-4 rounded-xl p-4">
      <div className="grid gap-4 sm:grid-cols-2">
        <label className={LABEL}>
          Quem te deve
          <input
            autoFocus
            value={who}
            maxLength={60}
            onChange={(e) => setWho(e.target.value)}
            aria-describedby={error ? `${key}-erro` : undefined}
            className={FIELD}
          />
        </label>
        {!fromExpense && (
          <label className={LABEL}>
            Quanto (R$)
            <MoneyInput
              value={amount}
              onChange={(e) => setAmount(e.target.value)}
              className={FIELD}
            />
          </label>
        )}
        <label className={LABEL}>
          Lembrar de cobrar em
          <input
            type="date"
            value={day}
            onChange={(e) => setDay(e.target.value)}
            className={FIELD}
          />
        </label>
        <label className={LABEL}>
          Do que é (se quiser)
          <input
            value={note}
            maxLength={120}
            onChange={(e) => setNote(e.target.value)}
            placeholder={fromExpense ? "Vale o nome do gasto" : "Almoço de sábado"}
            className={FIELD}
          />
        </label>
      </div>
      {!fromExpense && (
        <label className="flex min-h-11 items-center gap-3 text-sm">
          <input
            type="checkbox"
            checked={monthly}
            onChange={(e) => setMonthly(e.target.checked)}
            className="accent-brand size-4 shrink-0"
          />
          Repetir todo mês (internet, streaming dividido)
        </label>
      )}
      <p id={`${key}-erro`} role="alert" className="text-loss text-sm empty:hidden">
        {error ?? ""}
      </p>
      <div className="flex flex-wrap gap-3">
        <button type="submit" disabled={busy} className={BTN_PRIMARY}>
          Salvar
        </button>
        <button type="button" onClick={onCancel} className={BTN_SECONDARY}>
          Cancelar
        </button>
      </div>
    </form>
  );
}
