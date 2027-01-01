"use client";

import { useState } from "react";

import { BTN_PRIMARY, BTN_SECONDARY, FIELD_BASE, LABEL, NOTICE } from "@/components/ui";
import type { Receivable } from "@/lib/api";
import { formatMoney } from "@/lib/format";
import { todayIso } from "@/lib/forms";
import { count } from "@/lib/plural";
import { LATER, totalsByCurrency } from "@/lib/receivables";

/** "Mudar datas": quem está marcado, quanto soma e o novo dia de cobrar de todos. */
export function RemindMany({
  items,
  chosen,
  busy,
  hidden,
  onChoose,
  onSave,
  onCancel,
}: {
  /** Só os que já têm lembrete. */
  items: Receivable[];
  chosen: ReadonlySet<string>;
  busy: boolean;
  hidden: boolean;
  onChoose: (ids: string[]) => void;
  onSave: (day: string) => void;
  onCancel: () => void;
}) {
  const [day, setDay] = useState("");
  const marked = items.filter((item) => chosen.has(item.id ?? ""));
  const people = [...new Set(items.map((item) => item.who ?? ""))].filter(Boolean).sort();
  const idsOf = (list: Receivable[]) => list.map((item) => item.id ?? "");
  const sum = totalsByCurrency(marked)
    .map((t) => formatMoney(t.total, t.currency, hidden))
    .join(" + ");
  return (
    <form
      aria-label="Mudar o dia de cobrar de vários"
      className={`${NOTICE} flex flex-col gap-3 text-sm`}
      onSubmit={(event) => {
        event.preventDefault();
        if (day && marked.length > 0) onSave(day);
      }}
    >
      <p role="status" className="font-medium">
        {marked.length === 0
          ? "Marque quem vai mudar de dia."
          : `${count(marked.length, "marcado", "marcados")}, ${sum}`}
      </p>
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => onChoose(marked.length === items.length ? [] : idsOf(items))}
          className={BTN_SECONDARY}
        >
          {marked.length === items.length ? "Desmarcar todos" : "Marcar todos"}
        </button>
        {people.length > 1 && (
          <select
            aria-label="Marcar só os de uma pessoa"
            value=""
            onChange={(e) => onChoose(idsOf(items.filter((i) => i.who === e.target.value)))}
            className={FIELD_BASE}
          >
            <option value="" disabled>
              Só de uma pessoa
            </option>
            {people.map((who) => (
              <option key={who}>{who}</option>
            ))}
          </select>
        )}
      </div>
      <div className="flex flex-wrap items-end gap-3">
        <label className={LABEL}>
          Novo dia de cobrar
          <input
            type="date"
            required
            value={day}
            onChange={(e) => setDay(e.target.value)}
            className={FIELD_BASE}
          />
        </label>
        {LATER.map((option) => (
          <button
            key={option.label}
            type="button"
            onClick={() => setDay(option.from(todayIso()))}
            className={BTN_SECONDARY}
          >
            {option.label}
          </button>
        ))}
      </div>
      <div className="flex flex-wrap gap-2">
        <button
          type="submit"
          disabled={busy || marked.length === 0 || day === ""}
          className={BTN_PRIMARY}
        >
          Mudar as datas
        </button>
        <button type="button" onClick={onCancel} className={BTN_SECONDARY}>
          Cancelar
        </button>
      </div>
    </form>
  );
}
