"use client";

import { useState } from "react";

import { MoneyInput } from "@/components/number-input";
import { BTN_PRIMARY, FIELD, LABEL, ROW_LINK } from "@/components/ui";
import * as api from "@/lib/api";
import type { Holding } from "@/lib/api";
import { type BoxPart, MAX_PARTS, readSplit, restOf, valueToday } from "@/lib/boxes";
import { formatMoney } from "@/lib/format";

import { useSaving } from "./box-form";

const EMPTY: BoxPart = { name: "", amount: "" };

/** Divide uma caixinha em várias, com o nome e o valor que o app do banco mostra. */
export function BoxSplitForm({ box, onSaved }: { box: Holding; onSaved: () => Promise<void> }) {
  const [total, setTotal] = useState(valueToday(box).replace(".", ","));
  const [parts, setParts] = useState<BoxPart[]>([EMPTY, EMPTY]);
  const { busy, error, setError, save } = useSaving(onSaved);
  const rest = restOf(total, parts);
  const set = (index: number, patch: Partial<BoxPart>) =>
    setParts((old) => old.map((part, i) => (i === index ? { ...part, ...patch } : part)));
  return (
    <form
      noValidate
      className="flex flex-col gap-4"
      onSubmit={(event) => {
        event.preventDefault();
        const input = readSplit(total, parts);
        if (typeof input === "string") return setError(input);
        void save(() => api.splitBox(box.id, input));
      }}
    >
      <p className="text-muted text-sm">
        O banco só manda o total. Abra o app dele e copie o nome e o valor de cada caixinha: todas
        ficam com o banco e a taxa de {box.name}, e dá para editar depois.
      </p>
      <label className={LABEL}>
        Quanto há em {box.name} hoje (R$)
        <MoneyInput value={total} onChange={(e) => setTotal(e.target.value)} className={FIELD} />
      </label>
      {parts.map((part, index) => (
        <fieldset key={index} className="grid gap-3 sm:grid-cols-2">
          <legend className="sr-only">Caixinha {index + 1}</legend>
          <label className={LABEL}>
            Nome da caixinha {index + 1}
            <input
              value={part.name}
              maxLength={80}
              onChange={(e) => set(index, { name: e.target.value })}
              className={FIELD}
            />
          </label>
          <label className={LABEL}>
            Valor (R$)
            <MoneyInput
              value={part.amount}
              onChange={(e) => set(index, { amount: e.target.value })}
              className={FIELD}
            />
          </label>
        </fieldset>
      ))}
      {parts.length < MAX_PARTS && (
        <button
          type="button"
          onClick={() => setParts((old) => [...old, EMPTY])}
          className={`${ROW_LINK} -ml-3 self-start`}
        >
          Mais uma caixinha
        </button>
      )}
      <p role="status" className="text-sm">
        {rest !== null &&
          (rest.startsWith("-") ? (
            <span className="text-loss">
              Passou {formatMoney(rest.slice(1), "BRL")} do que há nela.
            </span>
          ) : rest === "0.00" ? (
            <>
              Tudo dividido: {box.name} encerra, e o histórico continua em Renda fixa, nas
              encerradas.
            </>
          ) : (
            <>
              Ficam <strong>{formatMoney(rest, "BRL")}</strong> em {box.name}, com o histórico.
            </>
          ))}
      </p>
      <p className="text-muted text-sm">
        Dividir não conta como rendimento. O imposto estimado das novas começa a contar de hoje,
        porque o banco não diz de quando é cada depósito.
      </p>
      {error && (
        <p role="alert" className="text-loss text-sm">
          {error}
        </p>
      )}
      <button type="submit" disabled={busy} className={BTN_PRIMARY}>
        {busy ? "Dividindo…" : "Dividir"}
      </button>
    </form>
  );
}
