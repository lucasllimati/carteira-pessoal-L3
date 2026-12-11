"use client";

import Link from "next/link";

import { useDarfAttention } from "@/components/darf-attention";
import { CalendarIcon } from "@/components/icons";
import { LoadError } from "@/components/load-error";
import { useResource } from "@/components/use-resource";
import { buildAgenda, nextDays, type AgendaItem } from "@/lib/agenda";
import { todayIso } from "@/lib/forms";
import { formatMoney } from "@/lib/format";

import { loadNextDays } from "./agenda/load";

const DAYS = 7;
const DAY = new Intl.DateTimeFormat("pt-BR", { day: "2-digit", month: "2-digit", timeZone: "UTC" });

const incoming = (item: AgendaItem) => item.kind === "income" || item.kind === "maturity";

/**
 * "Próximos 7 dias" da Visão geral: o que venceu sem pagamento (primeiro, com "vencido")
 * e o que vem na semana (faturas, DARF, proventos, vencimentos), até cinco itens; o resto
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
    <section
      aria-labelledby="proximos-dias"
      className="bg-surface flex h-full flex-col gap-3 rounded-2xl p-5"
    >
      <h2 id="proximos-dias" className="flex items-center gap-2 font-semibold">
        <CalendarIcon className="text-brand size-5" />
        Próximos 7 dias
      </h2>
      {items.length === 0 ? (
        <p className="text-muted text-sm">Nada vencendo nem para receber nos próximos 7 dias.</p>
      ) : (
        <ul className="divide-line flex flex-col divide-y text-sm">
          {items.map((item) => (
            <li key={item.id} className="flex items-baseline justify-between gap-3 py-2">
              <span className="min-w-0">
                <span className="text-muted tabular-nums">
                  {DAY.format(new Date(`${item.date}T00:00:00Z`))}
                </span>{" "}
                <span className="font-medium">{item.title}</span>
                {item.overdue && (
                  <span className="bg-warn-bg text-warn-ink ml-2 rounded-full px-2 py-0.5 text-xs font-semibold">
                    vencido
                  </span>
                )}
              </span>
              <span className="shrink-0 tabular-nums">
                {incoming(item) && <span className="sr-only">a receber </span>}
                {incoming(item) ? "+" : ""}
                {formatMoney(item.amount, item.currency, hidden)}
                {item.estimated && <span className="text-muted"> (estimado)</span>}
              </span>
            </li>
          ))}
        </ul>
      )}
      {state.data.failed.length > 0 && (
        <p className="text-muted text-xs">Sem {state.data.failed.join(", ")} agora.</p>
      )}
      <Link
        href="/agenda"
        className="text-brand mt-auto inline-flex min-h-11 items-center text-sm font-medium underline-offset-4 hover:underline"
      >
        {more > 0 ? `Ver agenda (mais ${more})` : "Ver agenda"}
      </Link>
    </section>
  );
}
