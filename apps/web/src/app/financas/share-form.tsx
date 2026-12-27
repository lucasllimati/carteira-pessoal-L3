"use client";

import { useId, useState } from "react";

import { MoneyInput } from "@/components/number-input";
import { BTN_PRIMARY, BTN_SECONDARY, FIELD, LABEL, ROW_ACTION } from "@/components/ui";
import { addDays } from "@/lib/agenda";
import type { FinanceTransaction } from "@/lib/api";
import { divideMoney, subtractMoney } from "@/lib/decimal";
import { formatMoney } from "@/lib/format";
import { DECIMAL_HINT, parseDecimalInput, todayIso } from "@/lib/forms";

const PEOPLE = [2, 3, 4, 5];

/** "Dividi com alguém": só a parte da pessoa conta como gasto, antes de o dinheiro voltar. */
export function ShareForm({
  item,
  hidden,
  busy,
  onSave,
}: {
  item: FinanceTransaction;
  hidden: boolean;
  busy: boolean;
  /** `null`: desfaz a divisão. */
  onSave: (own: string | null, reminder?: { who: string; remind_on: string }) => void;
}) {
  const key = useId();
  const paid = item.amount.replace("-", "");
  const [text, setText] = useState((item.own_share ?? "").replace(".", ","));
  const [who, setWho] = useState("");
  const [day, setDay] = useState(() => addDays(todayIso(), 7));
  const own = parseDecimalInput(text, 2);
  const others = own === null ? null : subtractMoney(paid, own);
  const tooMuch = others !== null && (others.startsWith("-") || others === "0.00");
  return (
    <form
      className="bg-mist flex flex-col gap-3 rounded-xl p-4"
      onSubmit={(event) => {
        event.preventDefault();
        if (own === null || tooMuch) return;
        const name = who.trim();
        onSave(own, name && day ? { who: name, remind_on: day } : undefined);
      }}
    >
      <div className="flex flex-wrap items-end gap-3">
        <div className="w-full sm:w-52">
          <label htmlFor={key} className={LABEL}>
            Quanto desse gasto é seu?
          </label>
          <MoneyInput
            id={key}
            value={text}
            onChange={(e) => setText(e.target.value)}
            aria-describedby={`${key}-info`}
            className={FIELD}
          />
        </div>
        <div
          role="group"
          aria-label="Atalhos: nada é meu, ou dividir em partes iguais"
          className="flex flex-wrap gap-2"
        >
          <button type="button" onClick={() => setText("0,00")} className={ROW_ACTION}>
            Nada
          </button>
          {PEOPLE.map((people) => (
            <button
              key={people}
              type="button"
              onClick={() => setText(divideMoney(paid, people).replace(".", ","))}
              className={ROW_ACTION}
            >
              Por {people}
            </button>
          ))}
        </div>
      </div>
      <p id={`${key}-info`} role="status" className="text-sm">
        {text.trim() === ""
          ? "Digite a sua parte ou divida em partes iguais, contando com você."
          : own === null
            ? `Valor inválido: ${DECIMAL_HINT}.`
            : tooMuch
              ? "Sua parte precisa ser menor que o valor do gasto."
              : `Os outros te devem ${formatMoney(others ?? "0.00", item.currency, hidden)}.`}
      </p>
      {/* Já dividido: o lembrete se cria e se muda na aba A receber. */}
      {item.own_share === null && (
        <div className="grid gap-3 sm:grid-cols-2">
          <label className={LABEL}>
            Quem te deve (se quiser um lembrete)
            <input
              value={who}
              maxLength={60}
              onChange={(e) => setWho(e.target.value)}
              className={FIELD}
            />
          </label>
          {who.trim() !== "" && (
            <label className={LABEL}>
              Lembrar de cobrar em
              <input
                type="date"
                value={day}
                onChange={(e) => setDay(e.target.value)}
                className={FIELD}
              />
            </label>
          )}
        </div>
      )}
      <div className="flex flex-wrap gap-3">
        <button type="submit" disabled={busy || own === null || tooMuch} className={BTN_PRIMARY}>
          Salvar divisão
        </button>
        {item.own_share !== null && (
          <button
            type="button"
            disabled={busy}
            onClick={() => onSave(null)}
            className={BTN_SECONDARY}
          >
            Desfazer divisão
          </button>
        )}
      </div>
    </form>
  );
}
