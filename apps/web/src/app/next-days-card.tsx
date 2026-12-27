"use client";

import { Card, CardHeader } from "@/components/card";

import { useDarfAttention } from "@/components/darf-attention";
import { LoadError } from "@/components/load-error";
import { useResource } from "@/components/use-resource";
import { buildAgenda, isIncoming, nextDays } from "@/lib/agenda";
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
  const { items, more } = nextDays(agenda);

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
            <li key={item.id} className="flex items-baseline justify-between gap-3 py-3">
              <span className="min-w-0">
                <span className="text-muted tabular-nums">{day(item.date)}</span>{" "}
                <span className="inline-block font-medium">{item.title}</span>
                {item.overdue && (
                  <span className="bg-warn-bg text-warn-ink ml-2 rounded-full px-2 py-0.5 text-xs font-semibold">
                    vencido
                  </span>
                )}
              </span>
              {item.amount !== null && (
                <span className="shrink-0 tabular-nums">
                  {isIncoming(item) && <span className="sr-only">a receber </span>}
                  {isIncoming(item) ? "+" : ""}
                  {formatMoney(item.amount, item.currency, hidden)}
                  {item.estimated && (
                    <span className="text-muted">
                      {" "}
                      ({item.kind === "darf" ? TO_CHECK : "estimado"})
                    </span>
                  )}
                </span>
              )}
            </li>
          ))}
        </ul>
      )}
      {state.data.failed.length > 0 && (
        <p className="text-muted text-xs">Sem {state.data.failed.join(", ")} agora.</p>
      )}
    </Card>
  );
}
