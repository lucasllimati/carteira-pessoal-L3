"use client";

import { Card, CardHeader } from "@/components/card";

import { useDarfAttention } from "@/components/darf-attention";
import { LoadError } from "@/components/load-error";
import { useResource } from "@/components/use-resource";
import { type AgendaItem, buildAgenda, isIncoming, nextDays } from "@/lib/agenda";
import { TO_CHECK } from "@/lib/cost-gaps";
import { todayIso } from "@/lib/forms";
import { formatDate, formatMoney } from "@/lib/format";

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
 * até cinco itens; o resto
 * fica na Agenda. Usa as mesmas regras da Agenda (`buildAgenda`), com menos leituras.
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
                <details>
                  <summary className="focus-visible:outline-brand flex cursor-pointer items-baseline justify-between gap-3 rounded focus-visible:outline-2">
                    <span className="min-w-0">
                      <span className="font-medium">{item.title}</span>{" "}
                      <span className="text-muted">({item.parts.length} cobranças)</span>
                    </span>
                    <Amount item={item} hidden={hidden} />
                  </summary>
                  <ul className="text-muted mt-2 flex flex-col gap-1 pl-3">
                    {item.parts.map((part) => (
                      <li key={part.id} className="flex items-baseline justify-between gap-3">
                        <span className="tabular-nums">{day(part.date)}</span>
                        <Amount item={part} hidden={hidden} />
                      </li>
                    ))}
                  </ul>
                </details>
              ) : (
                <span className="flex items-baseline justify-between gap-3">
                  <span className="min-w-0">
                    <span className="text-muted tabular-nums">{day(item.date)}</span>{" "}
                    <span className="inline-block font-medium">{item.title}</span>
                    {item.overdue && (
                      <span className="bg-warn-bg text-warn-ink ml-2 rounded-full px-2 py-0.5 text-xs font-semibold">
                        vencido
                      </span>
                    )}
                  </span>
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
