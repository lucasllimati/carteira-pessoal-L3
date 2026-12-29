"use client";

import { useId, useState } from "react";

import { MoneyInput } from "@/components/number-input";
import { BTN_PRIMARY, BTN_SECONDARY, FIELD, LABEL, ROW_LINK } from "@/components/ui";
import { addDays } from "@/lib/agenda";
import type { FinanceTransaction, Receivable, ReceivableInput } from "@/lib/api";
import { entryOf } from "@/lib/entry-name";
import { formatDate } from "@/lib/format";
import { DECIMAL_HINT, parseDecimalInput, todayIso } from "@/lib/forms";

import { EntryPicker } from "./entry-picker";

/** Quem deve, quanto e quando lembrar. Num gasto dividido, o valor é o que falta dele. */
export function ReceivableForm({
  current,
  fromExpense,
  start,
  busy,
  onSave,
  onCancel,
}: {
  current: Receivable | null;
  fromExpense: boolean;
  /** Um novo que já começa com quem e quanto (o acerto de um Pix). */
  start?: { who: string; amount: string };
  busy: boolean;
  /** `origin`: o gasto de que veio, escolhido no cadastro. */
  onSave: (body: ReceivableInput, origin: FinanceTransaction | null) => void;
  onCancel: () => void;
}) {
  const key = useId();
  const [who, setWho] = useState(current?.who ?? start?.who ?? "");
  const [note, setNote] = useState(current?.note ?? "");
  const [amount, setAmount] = useState(
    fromExpense ? "" : ((current ?? start)?.amount.replace(".", ",") ?? ""),
  );
  const [day, setDay] = useState(current?.remind_on ?? addDays(todayIso(), 7));
  const [monthly, setMonthly] = useState(current?.monthly ?? false);
  const [details, setDetails] = useState(current?.details ?? "");
  const [lentOn, setLentOn] = useState(current?.lent_on ?? "");
  const [dueOn, setDueOn] = useState(current?.due_on ?? "");
  const [origin, setOrigin] = useState<FinanceTransaction | null>(null);
  const [picking, setPicking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const typedAmount = parseDecimalInput(amount, 2);
  const valid =
    typedAmount !== null && !typedAmount.startsWith("-") && !/^0(\.0*)?$/.test(typedAmount);

  function submit(event: React.FormEvent) {
    event.preventDefault();
    const value = fromExpense ? null : parseDecimalInput(amount, 2);
    if (!who.trim()) return setError("Diga quem te deve.");
    if (!fromExpense && !valid) return setError(`Informe quanto falta receber (${DECIMAL_HINT}).`);
    if (!day) return setError("Escolha o dia do lembrete.");
    setError(null);
    onSave(
      {
        who: who.trim(),
        note: note.trim() || null,
        amount: value,
        remind_on: day,
        monthly: !fromExpense && monthly,
        details: details.trim() || null,
        lent_on: fromExpense ? null : lentOn || null,
        due_on: dueOn || null,
      },
      monthly ? null : origin,
    );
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
          Descrição
          <input
            value={note}
            maxLength={120}
            onChange={(e) => setNote(e.target.value)}
            placeholder={fromExpense ? "Vale o nome do gasto" : "Almoço de sábado"}
            className={FIELD}
          />
        </label>
        {!fromExpense && origin === null && (
          <label className={LABEL}>
            Quando emprestou (se quiser)
            <input
              type="date"
              value={lentOn}
              onChange={(e) => setLentOn(e.target.value)}
              className={FIELD}
            />
          </label>
        )}
        <label className={LABEL}>
          Combinou pagar até (se quiser)
          <input
            type="date"
            value={dueOn}
            onChange={(e) => setDueOn(e.target.value)}
            className={FIELD}
          />
        </label>
        <label className={LABEL}>
          Lembrar de cobrar em
          <input
            type="date"
            value={day}
            onChange={(e) => setDay(e.target.value)}
            className={FIELD}
          />
        </label>
        <label className={`${LABEL} sm:col-span-2`}>
          Observações (se quiser)
          <textarea
            value={details}
            maxLength={500}
            rows={3}
            onChange={(e) => setDetails(e.target.value)}
            placeholder="O que combinaram, em quantas vezes, chave Pix…"
            className={FIELD}
          />
        </label>
      </div>
      {current === null && !fromExpense && !monthly && (
        <div className="flex flex-col gap-3 text-sm">
          {origin ? (
            <p>
              Veio de <strong className="font-semibold">{entryOf(origin).name}</strong>, em{" "}
              {formatDate(origin.posted_on)}. Esta parte deixa de contar como gasto seu.{" "}
              <button type="button" onClick={() => setOrigin(null)} className={ROW_LINK}>
                Trocar
              </button>
            </p>
          ) : picking && valid && typedAmount ? (
            <EntryPicker
              side="expense"
              amount={typedAmount}
              near={lentOn || todayIso()}
              hidden={false}
              busy={busy}
              onPick={(item) => {
                setOrigin(item);
                setPicking(false);
              }}
            />
          ) : (
            <p>
              <button
                type="button"
                disabled={!valid}
                onClick={() => setPicking(true)}
                className={`${ROW_LINK} -ml-3`}
              >
                Ligar a um lançamento
              </button>
              {!valid && <span className="text-muted">Informe o valor antes.</span>}
            </p>
          )}
        </div>
      )}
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
