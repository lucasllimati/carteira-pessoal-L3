"use client";

import { useId, useState } from "react";

import { BTN_SECONDARY, FIELD, LABEL, ROW_ACTION, ROW_LINK } from "@/components/ui";
import type { Draft } from "@/lib/entry-editor";
import { MAX_RELATED, MAX_REMINDER, REASONS, withName } from "@/lib/entry-reminders";
import { todayIso } from "@/lib/forms";
import { LATER } from "@/lib/receivables";

type Section = { draft: Draft; set: (patch: Partial<Draft>) => void };

/** O que rever depois neste lançamento, com um dia se a pessoa quiser. */
export function ReminderFields({ draft, set }: Section) {
  const today = todayIso();
  return (
    <>
      <div role="group" aria-label="Motivo do lembrete" className="flex flex-wrap gap-2">
        {REASONS.map((reason) => (
          <button
            key={reason}
            type="button"
            aria-pressed={draft.reminder === reason}
            onClick={() => set({ reminder: draft.reminder === reason ? "" : reason })}
            className={`${ROW_ACTION} ${draft.reminder === reason ? "bg-mist" : ""}`}
          >
            {reason}
          </button>
        ))}
      </div>
      <div className="grid gap-3 sm:grid-cols-[minmax(0,1fr)_12rem]">
        <label className={LABEL}>
          O que lembrar
          <input
            value={draft.reminder}
            maxLength={MAX_REMINDER}
            onChange={(e) => set({ reminder: e.target.value })}
            placeholder="Dividir o jantar"
            className={FIELD}
          />
        </label>
        <label className={LABEL}>
          Quando (opcional)
          <input
            type="date"
            value={draft.reminder_on}
            onChange={(e) => set({ reminder_on: e.target.value })}
            className={FIELD}
          />
        </label>
      </div>
      <div className="flex flex-wrap items-center gap-1">
        {LATER.map((option) => (
          <button
            key={option.label}
            type="button"
            onClick={() => set({ reminder_on: option.from(today) })}
            className={ROW_LINK}
          >
            {option.label}
          </button>
        ))}
        {(draft.reminder || draft.reminder_on) && (
          <button
            type="button"
            onClick={() => set({ reminder: "", reminder_on: "" })}
            className={ROW_LINK}
          >
            Tirar o lembrete
          </button>
        )}
      </div>
      <p className="text-muted text-sm">
        Fica em Lançamentos, Lembretes, até você dizer que resolveu. No dia, aparece também em
        Pendências.
      </p>
    </>
  );
}

/** Quem tem a ver com o lançamento: só marca, não divide nem cobra. */
export function RelatedPeople({ draft, set, names }: Section & { names: readonly string[] }) {
  const [text, setText] = useState("");
  const list = useId();
  const add = (name: string) => {
    set({ related: withName(draft.related, name) });
    setText("");
  };
  const free = names.filter((name) => withName(draft.related, name).length > draft.related.length);
  return (
    <fieldset className="flex flex-col gap-2">
      <legend className="pb-1 text-sm font-medium">Pessoas ligadas a este lançamento</legend>
      <p className="text-muted text-sm">
        Só marca quem tem a ver, para achar depois. Não divide nem cobra. Se alguém te deve uma
        parte, escolha “Paguei por alguém ou dividi” no alto da janela.
      </p>
      {draft.related.length > 0 && (
        <ul className="flex flex-wrap gap-2">
          {draft.related.map((name) => (
            <li key={name}>
              <button
                type="button"
                onClick={() => set({ related: draft.related.filter((n) => n !== name) })}
                className={`${ROW_ACTION} bg-mist`}
              >
                <span className="sr-only">Tirar </span>
                {name}
                <span aria-hidden="true" className="ml-1.5">
                  ✕
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {draft.related.length < MAX_RELATED && (
        <div className="flex gap-2">
          <input
            aria-label="Nome da pessoa"
            value={text}
            maxLength={60}
            list={list}
            autoComplete="off"
            placeholder="Nome"
            onChange={(e) => setText(e.target.value)}
            // Escreveu e foi salvar sem tocar em "Pôr": o nome vale do mesmo jeito.
            onBlur={() => text.trim() && add(text)}
            onKeyDown={(e) => {
              if (e.key !== "Enter" || !text.trim()) return;
              e.preventDefault();
              add(text);
            }}
            className={`${FIELD} sm:w-60`}
          />
          <datalist id={list}>
            {free.map((name) => (
              <option key={name} value={name} />
            ))}
          </datalist>
          <button type="button" onClick={() => add(text)} className={BTN_SECONDARY}>
            Pôr
          </button>
        </div>
      )}
    </fieldset>
  );
}
