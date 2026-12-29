"use client";

import Link from "next/link";
import { useState } from "react";

import { useDarfAttention } from "@/components/darf-attention";
import { LoadError } from "@/components/load-error";
import { Segmented } from "@/components/segmented";
import { usePortfolio } from "@/components/portfolio-provider";
import { useResource } from "@/components/use-resource";
import { getRebalanceReminder } from "@/lib/api";
import type { AgendaGroup, AgendaItem, AgendaKind } from "@/lib/agenda";
import { AGENDA_KIND_LABEL, buildAgenda, groupAgenda, isIncoming } from "@/lib/agenda";
import { formatDate, formatMoney } from "@/lib/format";
import { todayIso } from "@/lib/forms";
import { reviewDue } from "@/lib/rebalance-reminder";

import { CalendarFile } from "./calendar-file";
import { loadAgenda, type AgendaData } from "./load";
import { YearDatesCard } from "./year-dates-card";
import { CARD } from "@/components/ui";

const DAYS = 60;
const HREF = {
  darf: "/imposto",
  invoice: "/financas?aba=cartoes",
  income: "/proventos",
  maturity: "/renda-fixa",
  recurring: "/financas?aba=lancamentos",
  receivable: "/financas?aba=receber",
  payable: "/financas?aba=receber",
  tax: "/imposto?aba=irpf",
} as const;

export function AgendaView() {
  const { state, reload } = useResource(loadAgenda);
  if (state.kind === "loading") {
    return (
      <div role="status" aria-label="Carregando a agenda" className="animate-pulse">
        <div className="bg-surface h-72 rounded-2xl" />
      </div>
    );
  }
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  return <Content data={state.data} reload={reload} />;
}

function Content({ data, reload }: { data: AgendaData; reload: () => Promise<void> }) {
  const { hidden } = usePortfolio();
  // O imposto já é calculado ao abrir o app: pedir de novo disputaria o mesmo cálculo.
  const darf = useDarfAttention();
  const reminder = useResource(getRebalanceReminder).state;
  const [kind, setKind] = useState<AgendaKind | "all">("all");
  const today = todayIso();
  const agenda = buildAgenda(
    { ...data, darfs: darf ? [...darf.past, ...darf.upcoming] : [] },
    today,
    DAYS,
  );
  // Só os tipos que existem viram filtro; se o tipo escolhido sumir, volta para tudo.
  const kinds = (Object.keys(AGENDA_KIND_LABEL) as AgendaKind[]).filter((value) =>
    agenda.upcoming.some((item) => item.kind === value),
  );
  const shownKind = kind !== "all" && kinds.includes(kind) ? kind : "all";
  const upcoming =
    shownKind === "all"
      ? agenda.upcoming
      : agenda.upcoming.filter((item) => item.kind === shownKind);

  return (
    <div className="flex flex-col gap-5">
      <h1 className="sr-only">Agenda</h1>
      <p className="text-muted">
        O que vence e o que entra nos próximos {DAYS} dias: DARF, faturas de cartão, proventos,
        vencimentos de investimentos, prazos do imposto de renda e lançamentos recorrentes que ainda
        não foram confirmados.
      </p>
      {data.failed.length > 0 && (
        <p role="alert" className="bg-warn-bg text-warn-ink rounded-2xl p-4 text-sm">
          Não foi possível carregar: {data.failed.join(", ")}.{" "}
          <button type="button" onClick={() => void reload()} className="font-semibold underline">
            Tentar de novo
          </button>
        </p>
      )}
      {!darf && (
        <p className="text-muted text-sm" role="status">
          O imposto ainda está sendo calculado (ou o servidor está ocupado): os DARFs entram quando
          ficar pronto.
        </p>
      )}

      {agenda.overdue.length > 0 && (
        <section aria-labelledby="agenda-atrasados" className="bg-loss/10 rounded-2xl p-5">
          <h2 id="agenda-atrasados" className="font-display text-lg font-semibold">
            Venceu e continua pendente
          </h2>
          <Items items={agenda.overdue} hidden={hidden} />
        </section>
      )}

      <section aria-labelledby="agenda-proximos" className={CARD}>
        <h2 id="agenda-proximos" className="font-display text-lg font-semibold">
          Próximos {DAYS} dias
        </h2>
        {kinds.length > 1 && (
          <Segmented
            label="Tipo de compromisso"
            value={shownKind}
            onChange={setKind}
            options={[
              { value: "all", label: "Tudo" },
              ...kinds.map((value) => ({ value, label: AGENDA_KIND_LABEL[value] })),
            ]}
          />
        )}
        {agenda.upcoming.length === 0 ? (
          <p className="text-muted text-sm">
            Nada com data por aqui. Cadastre um cartão em{" "}
            <Link href="/financas?aba=cartoes" className="text-brand underline">
              Finanças
            </Link>{" "}
            ou busque os anúncios em{" "}
            <Link href="/proventos" className="text-brand underline">
              Proventos
            </Link>
            .
          </p>
        ) : (
          groupAgenda(upcoming, today).map((group) => (
            <Group key={group.key} group={group} hidden={hidden} />
          ))
        )}
      </section>

      {reminder.kind === "ready" && reminder.data.next_on && (
        <p className="bg-surface rounded-2xl p-5 text-sm">
          {reviewDue(reminder.data, today)
            ? `Era para revisar a carteira em ${formatDate(reminder.data.next_on)}.`
            : `Próxima revisão da carteira: ${formatDate(reminder.data.next_on)}.`}{" "}
          <Link href="/analise/risco#rebalancear" className="text-brand font-medium underline">
            Ver o lembrete
          </Link>
        </p>
      )}

      {data.planned.length > 0 && (
        <section aria-labelledby="agenda-previstos" className={CARD}>
          <div>
            <h2 id="agenda-previstos" className="font-display text-lg font-semibold">
              Previstos neste mês, sem dia certo
            </h2>
            <p className="text-muted text-sm">
              Gastos da sua previsão que ainda não apareceram nos lançamentos.
            </p>
          </div>
          <ul className="divide-line divide-y text-sm">
            {data.planned.map((p) => (
              <li key={p.forecast_id} className="flex justify-between gap-3 py-2.5">
                <span className="min-w-0 break-words">{p.name}</span>
                <span className="tabular-nums">{formatMoney(p.amount, "BRL", hidden)}</span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {data.yearDates && <YearDatesCard dates={data.yearDates} />}

      {agenda.upcoming.length > 0 && <CalendarFile items={agenda.upcoming} />}
    </div>
  );
}

function Group({ group, hidden }: { group: AgendaGroup; hidden: boolean }) {
  const id = `agenda-${group.key}`;
  return (
    <section aria-labelledby={id}>
      <div className="border-line flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 border-b pb-1.5">
        <h3 id={id} className="font-semibold">
          {group.label}
        </h3>
        <p className="text-muted text-sm tabular-nums">
          {group.totals.map((t, index) => (
            <span key={t.currency}>
              {index > 0 && " · "}
              {t.incoming !== "0.00" && (
                <span className="text-gain">
                  entra +{formatMoney(t.incoming, t.currency, hidden)}
                </span>
              )}
              {t.incoming !== "0.00" && t.outgoing !== "0.00" && ", "}
              {t.outgoing !== "0.00" && (
                <span>sai −{formatMoney(t.outgoing, t.currency, hidden)}</span>
              )}
            </span>
          ))}
          {group.estimated && <span> (inclui estimados)</span>}
        </p>
      </div>
      <Items items={group.items} hidden={hidden} />
    </section>
  );
}

function Items({ items, hidden }: { items: AgendaItem[]; hidden: boolean }) {
  return (
    <ul className="divide-line divide-y">
      {items.map((item) => (
        <li key={item.id} className="flex flex-wrap items-baseline gap-x-4 gap-y-1 py-3">
          <span className="text-muted basis-full text-sm tabular-nums sm:w-24 sm:shrink-0 sm:basis-auto">
            {formatDate(item.date)}
          </span>
          <Link
            href={HREF[item.kind]}
            className="min-w-0 flex-1 font-medium underline-offset-4 hover:underline"
          >
            {item.title}
            {item.estimated && (
              <span className="text-muted text-sm font-normal">
                {item.kind === "invoice" ? " · ainda aberta" : ` · ${item.note ?? "estimado"}`}
              </span>
            )}
          </Link>
          {item.amount !== null && (
            <span className={`font-semibold tabular-nums ${isIncoming(item) ? "text-gain" : ""}`}>
              <span className="sr-only">{isIncoming(item) ? "a receber " : "a pagar "}</span>
              {isIncoming(item) ? "+" : "−"}
              {formatMoney(item.amount, item.currency, hidden)}
            </span>
          )}
        </li>
      ))}
    </ul>
  );
}
