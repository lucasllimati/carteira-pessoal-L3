"use client";

import { Card, CardHeader } from "@/components/card";

import { useDarfAttention } from "@/components/darf-attention";
import { ChevronRightIcon } from "@/components/icons";
import { LoadError } from "@/components/load-error";
import { useResource } from "@/components/use-resource";
import { type AgendaItem, buildAgenda, isIncoming, type NextDayItem, nextDays } from "@/lib/agenda";
import { TO_CHECK } from "@/lib/cost-gaps";
import { todayIso } from "@/lib/forms";
import { formatDate, formatMoney } from "@/lib/format";
import { count } from "@/lib/plural";

import { LastVisit } from "./last-visit";
import { loadNextDays } from "./agenda/load";
import { Reminders } from "./reminders";

const DAYS = 7;
/** O dia e o mês bastam para esta semana; o que venceu em outro ano leva o ano. */
const day = (iso: string) =>
  iso.slice(0, 4) === todayIso().slice(0, 4)
    ? DAY.format(new Date(`${iso}T00:00:00Z`))
    : formatDate(iso);

const DAY = new Intl.DateTimeFormat("pt-BR", { day: "2-digit", month: "2-digit", timeZone: "UTC" });

/**
 * "Próximos 7 dias" da Visão geral: o que venceu sem pagamento (primeiro, com "vencido")
 * e o que vem na semana (faturas, DARF, proventos, vencimentos, recorrentes ainda não lançados),
 * até cinco itens; o resto fica na Agenda. Toda linha tem as mesmas colunas (dia, o quê e
 * valor); a que soma várias cobranças da mesma pessoa abre para mostrar cada uma. Usa as mesmas regras da Agenda (`buildAgenda`), com menos leituras.
 */
export function NextDaysCard({ hidden }: { hidden: boolean }) {
  const { state, reload } = useResource(loadNextDays);
  const darf = useDarfAttention();

  if (state.kind === "loading") {
    return (
      <div role="status" className="bg-surface h-56 animate-pulse rounded-2xl">
        <span className="sr-only">Carregando os próximos dias…</span>
      </div>
    );
  }
  if (state.kind === "error") {
    return (
      <LoadError message={`Os próximos dias não carregaram: ${state.message}`} onRetry={reload} />
    );
  }
  const agenda = buildAgenda(
    { ...state.data, darfs: darf ? [...darf.past, ...darf.upcoming] : [] },
    todayIso(),
    DAYS,
  );
  const { items, more, totals } = nextDays(agenda);

  return (
    <Card labelledBy="proximos-dias" className="h-full">
      <CardHeader
        id="proximos-dias"
        title="Próximos 7 dias"
        action={{ label: more > 0 ? `Ver agenda (mais ${more})` : "Ver agenda", href: "/agenda" }}
      />
      <LastVisit sources={state.data} hidden={hidden} />
      <Reminders />
      {items.length === 0 ? (
        <p className="text-muted text-sm">Nada vencendo nem para receber nos próximos 7 dias.</p>
      ) : (
        <ul className="divide-line flex flex-col divide-y text-sm">
          {items.map((item) => (
            <li key={item.id} className="py-3">
              {item.parts ? (
                <Grouped item={item} parts={item.parts} hidden={hidden} />
              ) : (
                <span className={ROW}>
                  <Day iso={item.date} />
                  <Title item={item} />
                  <Amount item={item} hidden={hidden} />
                </span>
              )}
            </li>
          ))}
        </ul>
      )}
      {items.length > 0 && (
        <dl className="border-line mt-auto flex flex-wrap gap-x-6 gap-y-1 border-t pt-3 text-sm">
          {totals.flatMap((total) =>
            (["incoming", "outgoing"] as const)
              .filter((way) => total[way] !== "0.00")
              .map((way) => (
                <div key={`${total.currency}-${way}`} className="flex gap-1.5">
                  <dt className="text-muted">{way === "incoming" ? "A receber" : "A pagar"}</dt>
                  <dd className="font-semibold tabular-nums">
                    {formatMoney(total[way], total.currency, hidden)}
                  </dd>
                </div>
              )),
          )}
        </dl>
      )}
      {state.data.failed.length > 0 && (
        <p className="text-muted text-xs">Sem {state.data.failed.join(", ")} agora.</p>
      )}
    </Card>
  );
}

const ROW = "grid grid-cols-[auto_minmax(0,1fr)_auto] items-baseline gap-x-3";

const Day = ({ iso }: { iso: string }) => (
  <span className="text-muted min-w-10 tabular-nums">{day(iso)}</span>
);

function Title({ item }: { item: NextDayItem }) {
  return (
    <span className="min-w-0 break-words">
      <span className="font-medium">{item.title}</span>
      {item.overdue && (
        <span className="bg-warn-bg text-warn-ink ml-2 rounded-full px-2 py-0.5 text-xs font-semibold">
          vencido
        </span>
      )}
    </span>
  );
}

/** Várias cobranças da mesma pessoa: a soma nas mesmas colunas das outras linhas. */
export function Grouped({
  item,
  parts,
  hidden,
}: {
  item: NextDayItem;
  parts: AgendaItem[];
  hidden: boolean;
}) {
  const sameDay = parts.every((part) => part.date === item.date);
  return (
    <details className="group">
      <summary
        className={`${ROW} focus-visible:outline-brand cursor-pointer list-none rounded before:hidden! focus-visible:outline-2`}
      >
        <Day iso={item.date} />
        <span className="flex min-w-0 flex-wrap items-baseline gap-x-2">
          <Title item={item} />
          <span className="text-muted inline-flex items-center gap-0.5 text-xs">
            {count(parts.length, "cobrança")}
            <ChevronRightIcon className="size-3.5 transition-transform group-open:rotate-90 motion-reduce:transition-none" />
          </span>
        </span>
        <Amount item={item} hidden={hidden} />
      </summary>
      <ul className="text-muted mt-2 flex flex-col gap-1.5 text-xs">
        {parts.map((part, index) => (
          <li key={part.id} className={ROW}>
            {/* O dia só se repete quando muda de uma para outra. */}
            <span className="min-w-10 text-sm tabular-nums">{!sameDay && day(part.date)}</span>
            <span className="min-w-0 break-words">{part.what || `Cobrança ${index + 1}`}</span>
            <Amount item={part} hidden={hidden} />
          </li>
        ))}
      </ul>
    </details>
  );
}

function Amount({ item, hidden }: { item: AgendaItem; hidden: boolean }) {
  if (item.amount === null) return null;
  return (
    <span className="shrink-0 tabular-nums">
      {isIncoming(item) && <span className="sr-only">a receber </span>}
      {isIncoming(item) ? "+" : ""}
      {formatMoney(item.amount, item.currency, hidden)}
      {item.estimated && (
        <span className="text-muted"> ({item.kind === "darf" ? TO_CHECK : "estimado"})</span>
      )}
    </span>
  );
}
