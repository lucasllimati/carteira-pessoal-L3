"use client";

import { CARD, CARD_TITLE, KPI_1, KPI_3, KPI_LABEL, SUBTITLE } from "@/components/ui";
import type { Receivables } from "@/lib/api";
import { formatDate, formatMoney, toChartNumber } from "@/lib/format";
import { byPerson, owedSince, totalsByCurrency, waitText } from "@/lib/receivables";

/** "Você está pagando pelos outros": quanto, há quanto tempo, quem, e o que já desistiu. */
export function PayingCard({
  data,
  today,
  hidden,
  action,
  children,
}: {
  data: Receivables;
  today: string;
  hidden: boolean;
  action: React.ReactNode;
  children?: React.ReactNode;
}) {
  const totals = totalsByCurrency(data.open);
  const lost = totalsByCurrency(data.given_up);
  const oldest = owedSince(data.open);
  const people = byPerson(data.open);
  const biggest = Math.max(...people.map((p) => toChartNumber(p.brl)), 0);
  const join = (list: typeof totals) =>
    list.map((t) => formatMoney(t.total, t.currency, hidden)).join(" + ");
  return (
    <section aria-labelledby="a-receber" className={CARD}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1 basis-64">
          <h2 id="a-receber" className={CARD_TITLE}>
            {data.open.length > 0 ? "Você está pagando pelos outros" : "A receber"}
          </h2>
          {totals.length > 0 && <p className={`${KPI_1} mt-1`}>{join(totals)}</p>}
          <p className={SUBTITLE}>
            {data.open.length > 0
              ? "É o que já saiu do seu bolso e falta voltar. A previsão do saldo não conta com esse dinheiro."
              : "Quem te deve e quando cobrar. O lembrete aparece aqui, na Visão geral, na Agenda e no celular, se você ligou os avisos."}
          </p>
        </div>
        {action}
      </div>
      {(oldest !== null || lost.length > 0) && (
        <dl className="grid grid-cols-2 gap-4 sm:grid-cols-3">
          {oldest !== null && (
            <div>
              <dt className={KPI_LABEL}>Esperando há</dt>
              <dd className={KPI_3}>{waitText(oldest, today)}</dd>
              <dd className="text-muted text-xs">desde {formatDate(oldest)}</dd>
            </div>
          )}
          {lost.length > 0 && (
            <div>
              <dt className={KPI_LABEL}>Desistiu neste ano</dt>
              <dd className={`${KPI_3} text-loss`}>{join(lost)}</dd>
            </div>
          )}
        </dl>
      )}
      {people.length > 1 && (
        <ul aria-label="Total por pessoa" className="flex flex-col gap-3 text-sm">
          {people.map((person) => (
            <li key={person.who} className="flex flex-col gap-1">
              <span className="flex justify-between gap-4">
                <span className="min-w-0 break-words">{person.who}</span>
                <strong className="shrink-0 font-semibold tabular-nums">
                  {join(person.totals)}
                </strong>
              </span>
              {!hidden && biggest > 0 && (
                <span aria-hidden="true" className="bg-mist h-2 overflow-hidden rounded-full">
                  <span
                    className="bg-series-1 block h-full rounded-full"
                    style={{ width: `${(toChartNumber(person.brl) / biggest) * 100}%` }}
                  />
                </span>
              )}
            </li>
          ))}
        </ul>
      )}
      {children}
    </section>
  );
}
