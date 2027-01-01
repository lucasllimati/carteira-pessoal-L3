"use client";

import { useState } from "react";

import { ChartLegend, useLegend } from "@/components/charts/chart-legend";
import { usePortfolio } from "@/components/portfolio-provider";
import { BTN_LINK, BTN_SECONDARY, CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import * as api from "@/lib/api";
import { sumMoney } from "@/lib/decimal";
import {
  type CurrencyCode,
  formatDate,
  formatMoney,
  formatMonthLong,
  formatPerUnit,
} from "@/lib/format";
import {
  addMonths,
  calendarItems,
  type CalendarItem,
  followedItems,
  monthWeeks,
} from "@/lib/income-calendar";

const WEEK = ["dom", "seg", "ter", "qua", "qui", "sex", "sáb"];
const WHAT: Record<CalendarItem["what"], string> = {
  pay: "pagamento",
  com: "data com",
  ex: "data-ex",
};
/** Um por vez no provedor público; mais que isso demoraria demais. */
const MAX_FOLLOWED = 12;
const PER_DAY = 2;

type Followed =
  | { kind: "off" }
  | { kind: "loading" }
  | { kind: "ready"; items: CalendarItem[]; note: string | null }
  | { kind: "error"; message: string };

/**
 * O mês em calendário: o que caiu, o que vai cair e as datas com já anunciadas. Os acompanhados
 * entram só a pedido, porque o código deles sai para o histórico público.
 */
export function IncomeCalendar({
  events,
  announced,
  currency,
  today,
  hidden,
}: {
  events: readonly api.IncomeEventItem[];
  announced: readonly api.IncomeAnnounced[];
  currency: CurrencyCode;
  today: string;
  hidden: boolean;
}) {
  const { quotes } = usePortfolio();
  const [month, setMonth] = useState(today.slice(0, 7));
  const [day, setDay] = useState<string | null>(null);
  const [followed, setFollowed] = useState<Followed>({ kind: "off" });
  const kinds = KINDS.filter(
    ({ key }) => key !== "followed" || (followed.kind === "ready" && followed.items.length > 0),
  );
  const legend = useLegend(kinds.map(({ key }) => key));

  async function follow() {
    setFollowed({ kind: "loading" });
    try {
      const { items: list } = await api.getWatchlist(false);
      const asked = list.slice(0, MAX_FOLLOWED);
      const found = await Promise.allSettled(
        asked.map((item) => api.getAssetPublicHistory(item.ticker, item.currency)),
      );
      const items = followedItems(
        found.flatMap((result) => (result.status === "fulfilled" ? [result.value] : [])),
      );
      const failed = asked.filter((_, i) => found[i].status === "rejected").map((a) => a.ticker);
      setFollowed({
        kind: "ready",
        items,
        note:
          list.length === 0
            ? "Nenhum ativo na sua lista de acompanhamento (em Análise, Oportunidades)."
            : [
                "Dos acompanhados, o histórico público traz só a data-ex e o valor bruto por cota do que já foi pago.",
                failed.length > 0 && `Sem resposta para ${failed.join(", ")}.`,
                list.length > MAX_FOLLOWED && `Só os ${MAX_FOLLOWED} primeiros da lista.`,
              ]
                .filter(Boolean)
                .join(" "),
      });
    } catch (error) {
      setFollowed({
        kind: "error",
        message: error instanceof Error ? error.message : "Não foi possível carregar.",
      });
    }
  }

  const items = [
    ...calendarItems(events, announced),
    ...(followed.kind === "ready" ? followed.items : []),
  ]
    .filter((item) => item.day.startsWith(month))
    .sort((a, b) => a.day.localeCompare(b.day) || a.ticker.localeCompare(b.ticker));
  const visible = items.filter((item) => legend.isOn(kindOf(item)));
  const byDay = Map.groupBy(visible, (item) => item.day);
  const listed = day ? (byDay.get(day) ?? []) : visible;
  const pays = items.filter((i) => i.what === "pay" && i.amount !== null);
  const total = (keep: (item: CalendarItem) => boolean) =>
    formatMoney(sumMoney(pays.filter(keep).map((i) => i.amount!)), currency, hidden);
  const go = (step: number) => {
    setMonth(addMonths(month, step));
    setDay(null);
  };
  const money = (item: CalendarItem) =>
    item.amount === null
      ? "valor a calcular"
      : item.followed
        ? `${formatPerUnit(item.amount, item.currency, false)} por cota`
        : formatMoney(item.amount, item.currency, hidden);

  return (
    <section aria-labelledby="calendario-proventos" className={CARD}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id="calendario-proventos" className={CARD_TITLE}>
            Calendário
          </h2>
          <p className={SUBTITLE}>
            Recebido {total((i) => i.day <= today)} · a receber {total((i) => i.day > today)}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            aria-label="Mês anterior"
            onClick={() => go(-1)}
            className={BTN_SECONDARY}
          >
            ←
          </button>
          <span aria-live="polite" className="min-w-32 text-center text-sm font-semibold">
            {formatMonthLong(month)}
          </span>
          <button
            type="button"
            aria-label="Mês seguinte"
            onClick={() => go(1)}
            className={BTN_SECONDARY}
          >
            →
          </button>
        </div>
      </div>
      <div className="grid gap-5 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <table className="w-full table-fixed self-start text-xs">
          <thead className="text-muted">
            <tr>
              {WEEK.map((name) => (
                <th key={name} scope="col" className="pb-1 font-medium">
                  {name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {monthWeeks(month).map((week, i) => (
              <tr key={i}>
                {week.map((date, column) => {
                  const here = date ? (byDay.get(date) ?? []) : [];
                  return (
                    <td key={column} className="p-0.5 align-top">
                      {date && (
                        <DayCell
                          date={date}
                          items={here}
                          today={date === today}
                          chosen={date === day}
                          onChoose={() => setDay(day === date ? null : date)}
                        />
                      )}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
        <div className="flex min-w-0 flex-col gap-2">
          <h3 className="flex min-h-9 items-center justify-between gap-3 text-sm font-semibold">
            {day ? formatDate(day) : "O mês inteiro"}
            {day && (
              <button type="button" onClick={() => setDay(null)} className={BTN_LINK}>
                Ver o mês
              </button>
            )}
          </h3>
          {listed.length === 0 ? (
            <p className="text-muted text-sm">Nada neste mês.</p>
          ) : (
            <ul
              tabIndex={0}
              aria-label="Datas do período"
              className="divide-line focus-visible:outline-brand max-h-80 divide-y overflow-y-auto text-sm focus-visible:outline-2"
            >
              {listed.map((item) => (
                <li key={item.key} className="flex justify-between gap-3 py-2">
                  <span className="min-w-0">
                    <span className="font-medium">{item.ticker}</span>
                    <span className="text-muted block text-xs">
                      {formatDate(item.day)}, {WHAT[item.what]}
                      {item.followed ? ", acompanhado" : item.estimated ? ", estimado" : ""}
                    </span>
                  </span>
                  <span className="text-right tabular-nums">{money(item)}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs">
        <ChartLegend
          legend={legend}
          items={kinds.map(({ key, name, tone }) => ({
            key,
            name,
            mark: <span className={`${tone} size-2.5 rounded-sm`} />,
          }))}
        />
        {quotes && (followed.kind === "off" || followed.kind === "loading") && (
          <button
            type="button"
            disabled={followed.kind === "loading"}
            onClick={() => void follow()}
            className={BTN_LINK}
          >
            {followed.kind === "loading" ? "Buscando…" : "Incluir os que acompanho"}
          </button>
        )}
        {followed.kind === "ready" && (
          <button type="button" onClick={() => setFollowed({ kind: "off" })} className={BTN_LINK}>
            Tirar os que acompanho
          </button>
        )}
      </div>
      {followed.kind === "ready" && followed.note && (
        <p className="text-muted text-xs">{followed.note}</p>
      )}
      {followed.kind === "error" && (
        <p role="alert" className="text-sm">
          {followed.message}{" "}
          <button type="button" onClick={() => void follow()} className="font-semibold underline">
            Tentar de novo
          </button>
        </p>
      )}
    </section>
  );
}

const KINDS = [
  { key: "pay", name: "pagamento", tone: "bg-series-1" },
  { key: "with", name: "data com", tone: "bg-series-2" },
  { key: "followed", name: "acompanhado", tone: "bg-muted" },
];
const kindOf = (item: CalendarItem) =>
  item.followed ? "followed" : item.what === "pay" ? "pay" : "with";
const tone = (item: CalendarItem) => KINDS.find(({ key }) => key === kindOf(item))!.tone;

function DayCell({
  date,
  items,
  today,
  chosen,
  onChoose,
}: {
  date: string;
  items: CalendarItem[];
  today: boolean;
  chosen: boolean;
  onChoose: () => void;
}) {
  const number = (
    <span className={today ? "bg-brand text-surface rounded-full px-1.5 font-semibold" : ""}>
      {Number(date.slice(8))}
      {today && <span className="sr-only"> (hoje)</span>}
    </span>
  );
  const box = "flex min-h-11 w-full flex-col items-start gap-0.5 rounded-lg p-1 sm:min-h-16";
  if (items.length === 0) return <div className={`${box} text-muted`}>{number}</div>;
  return (
    <button
      type="button"
      aria-pressed={chosen}
      aria-label={`${formatDate(date)}: ${items.map((i) => `${i.ticker} ${WHAT[i.what]}`).join(", ")}`}
      onClick={onChoose}
      className={`${box} bg-mist focus-visible:outline-brand hover:ring-muted aria-pressed:ring-brand text-left hover:ring-1 focus-visible:outline-2 aria-pressed:ring-2`}
    >
      {number}
      {items.slice(0, PER_DAY).map((item) => (
        <span key={item.key} className="flex w-full min-w-0 items-center gap-1">
          <span aria-hidden="true" className={`${tone(item)} size-2 shrink-0 rounded-sm`} />
          <span className="hidden truncate sm:inline">{item.ticker}</span>
        </span>
      ))}
      {items.length > PER_DAY && <span className="text-muted">+{items.length - PER_DAY}</span>}
    </button>
  );
}
