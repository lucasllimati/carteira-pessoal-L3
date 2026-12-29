"use client";

import Link from "next/link";
import { useState } from "react";

import { Pulse } from "@/components/card";
import { LoadError } from "@/components/load-error";
import { usePortfolio } from "@/components/portfolio-provider";
import { BTN_LINK, BTN_PRIMARY, CARD, CARD_TITLE, FIELD, LABEL } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { entryOf } from "@/lib/entry-name";
import { formatDate, formatMoney } from "@/lib/format";
import { todayIso } from "@/lib/forms";
import { count } from "@/lib/plural";

/** O que cada pessoa gastou, pagou e ainda deve, para conferir junto ou mandar em PDF. */
export function PeopleStatement() {
  const { hidden } = usePortfolio();
  const { state, reload } = useResource(api.getPeople);
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  if (state.kind === "loading") {
    return <Pulse label="Montando o extrato…" className="bg-surface h-96 rounded-2xl" />;
  }
  return <Statement data={state.data} hidden={hidden} />;
}

export function Statement({ data, hidden }: { data: api.People; hidden: boolean }) {
  const [who, setWho] = useState(data.people[0]?.who ?? "");
  const person = data.people.find((p) => p.who === who) ?? data.people[0];
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  return (
    <div className="flex max-w-3xl flex-col gap-6 print:gap-4">
      <h1 className="sr-only">Extrato por pessoa</h1>
      <div className="flex flex-col gap-3 print:hidden">
        <Link href="/financas?aba=receber" className={`${BTN_LINK} self-start`}>
          Voltar para A receber
        </Link>
        {person && (
          <div className="flex flex-wrap items-end gap-3">
            <label className={`${LABEL} min-w-56`}>
              Pessoa
              <select
                value={person.who}
                onChange={(event) => setWho(event.target.value)}
                className={FIELD}
              >
                {data.people.map((p) => (
                  <option key={p.who} value={p.who}>
                    {p.who}
                  </option>
                ))}
              </select>
            </label>
            <button type="button" onClick={() => window.print()} className={BTN_PRIMARY}>
              Imprimir ou salvar em PDF
            </button>
          </div>
        )}
      </div>
      {!person ? (
        <p className="text-muted text-sm">
          Ninguém por aqui ainda. Em Lançamentos, abra um gasto e use “Dividir com pessoas”.
        </p>
      ) : (
        <section aria-labelledby="extrato-pessoa" className={CARD}>
          <div>
            <h2 id="extrato-pessoa" className={CARD_TITLE}>
              {person.who}
            </h2>
            <p className="text-muted text-sm">Até {formatDate(todayIso())}</p>
          </div>
          <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            {[
              ["Gastou", person.spent],
              ["Pagou", person.paid],
              ["Falta pagar", person.owed],
              ["Crédito", person.credit],
            ].map(([label, value]) => (
              <div key={label}>
                <dt className="text-muted text-sm">{label}</dt>
                <dd className="font-semibold tabular-nums">{money(value)}</dd>
              </div>
            ))}
          </dl>
          <ul className="divide-line divide-y text-sm">
            {person.lines.map((line, index) => (
              <li
                key={`${line.on}-${line.kind}-${line.entry?.id ?? "avulso"}-${index}`}
                className="flex break-inside-avoid items-start justify-between gap-3 py-2.5"
              >
                <span className="min-w-0 break-words">
                  <span className="block font-medium">
                    {line.kind === "paid"
                      ? "Pagamento"
                      : line.entry
                        ? entryOf(line.entry).name
                        : (line.note ?? "Emprestado")}
                  </span>
                  <span className="text-muted">{formatDate(line.on)}</span>
                </span>
                <span
                  className={`shrink-0 tabular-nums ${line.kind === "paid" ? "text-gain font-semibold" : ""}`}
                >
                  {!hidden && (line.kind === "paid" ? "− " : "")}
                  {money(line.amount)}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}
      <p className="text-muted text-xs print:hidden">
        Gastou é a parte da pessoa nos gastos divididos e no que você emprestou. Uma devolução
        antiga, de um gasto dividido entre várias pessoas, não diz de quem foi e fica de fora.
        {data.other_currency > 0 &&
          ` ${count(data.other_currency, "gasto em outra moeda também fica", "gastos em outra moeda também ficam")} de fora.`}
      </p>
    </div>
  );
}
