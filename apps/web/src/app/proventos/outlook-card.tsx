"use client";

import { useState } from "react";

import { ColumnChart } from "@/components/charts/column-chart";
import { StatRow } from "@/components/charts/stat-row";
import { Segmented } from "@/components/segmented";
import { CARD } from "@/components/ui";
import type * as api from "@/lib/api";
import { amountStats } from "@/lib/chart-stats";
import { divideMoney, sumMoney } from "@/lib/decimal";
import {
  formatCompactMoney,
  formatDate,
  formatMoney,
  formatMonth,
  formatMonthLong,
  toChartNumber,
  type CurrencyCode,
} from "@/lib/format";
import { certainOf, NOTHING, projectedPart } from "@/lib/income-projection";

import { AnnouncedList } from "./announced-list";
import { OutlookAssets } from "./outlook-assets";
import { OutlookMonths, type OutlookView } from "./outlook-months";
import { ProjectionCheck } from "./projection-check";

const MAX_AGENDA = 8;
const VIEWS: { value: OutlookView; label: string }[] = [
  { value: "all", label: "Tudo" },
  { value: "sure", label: "Confirmado" },
  { value: "guess", label: "Projeção" },
];
const ABOUT: Record<OutlookView, string> = {
  all: "Próximos 12 meses, da projeção pessimista à normal. É uma referência, não uma promessa.",
  sure: "Próximos 12 meses, só o que já tem data e valor: lançado, com a data com passada ou anunciado.",
  guess: "Próximos 12 meses, só o que ainda não foi anunciado, pelo que cada ativo costuma pagar.",
};

/**
 * O que vem pela frente (ADR 0057): a faixa dos próximos 12 meses, da projeção pessimista à
 * normal, com a escolha de ver tudo, só o confirmado ou só a projeção; cada mês aberto nos ativos
 * de cada parte; a conta de cada ativo; e a conferência da projeção com o que caiu nos meses
 * fechados. O eventual aparece à parte, fora das somas. Oculto: sem valores e sem gráfico.
 */
export function OutlookCard({
  outlook,
  thisMonth,
  checked,
  events,
  announced,
  currency,
  today,
  hidden,
}: {
  outlook: api.IncomeOutlookMonth[];
  /** O que falta cair no mês em curso. */
  thisMonth: api.IncomeOutlookMonth[];
  checked: api.IncomeCheckedMonth[];
  events: api.IncomeEventItem[];
  announced: api.IncomeAnnounced[];
  currency: CurrencyCode;
  today: string;
  hidden: boolean;
}) {
  const [view, setView] = useState<OutlookView>("all");
  const mine = <T extends { currency: CurrencyCode }>(items: readonly T[]) =>
    items.filter((item) => item.currency === currency);
  const months = mine(outlook);
  const current = mine(thisMonth).filter((m) => m.assets.length > 0);
  const upcoming = mine(events)
    .filter((e) => e.pay_date > today)
    .sort((a, b) => a.pay_date.localeCompare(b.pay_date));
  const waiting = currency === "BRL" ? announced : []; // a B3 anuncia em reais
  // Sem nada no histórico nem anunciado como provento, não há total nem gráfico a mostrar.
  const reference = months.some((m) => m.expected !== NOTHING || m.eventual !== NOTHING);
  if (!reference && upcoming.length + waiting.length === 0) return null;

  const money = (value: string) => formatMoney(value, currency, hidden);
  const sum = (pick: (m: api.IncomeOutlookMonth) => string) => sumMoney(months.map(pick));
  const [total, low, eventual] = [
    sum((m) => m.expected),
    sum((m) => m.low),
    sum((m) => m.eventual),
  ];
  const parts = {
    confirmed: (m: api.IncomeOutlookMonth) => sumMoney([m.recorded, m.estimated]),
    announced: (m: api.IncomeOutlookMonth) => m.announced,
    projected: (m: api.IncomeOutlookMonth) => projectedPart(m, "normal"),
  };
  const shownOf = {
    all: (m: api.IncomeOutlookMonth) => m.expected,
    sure: certainOf,
    guess: parts.projected,
  }[view];
  const series = [
    { name: "Confirmado", colorClass: "bg-series-1", of: parts.confirmed, view: "sure" },
    { name: "Anunciado", colorClass: "bg-series-2", of: parts.announced, view: "sure" },
    { name: "Projetado", colorClass: "bg-[var(--cat-1)]", of: parts.projected, view: "guess" },
  ].filter((part) => view === "all" || part.view === view);
  const everything = view === "all";
  const stats = amountStats(months.map((m) => ({ key: m.month, amount: shownOf(m) })));
  const headline = everything
    ? low === total
      ? money(total)
      : `${money(low)} a ${money(total)}`
    : money(sum(shownOf));
  return (
    <section aria-labelledby="proventos-pela-frente" className={CARD}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1 basis-72">
          <h2 id="proventos-pela-frente" className="font-display text-lg font-semibold">
            O que vem pela frente
          </h2>
          <p className={reference ? "text-muted text-sm" : "hidden"}>{ABOUT[view]}</p>
        </div>
        {reference && (
          <Segmented
            label="Confirmado ou projeção"
            options={VIEWS}
            value={view}
            onChange={setView}
          />
        )}
      </div>
      {reference && (
        <>
          <p className="font-display text-2xl font-semibold tabular-nums">
            {headline}
            <span className="text-muted text-sm font-normal"> em 12 meses</span>
          </p>
          {hidden ? (
            <p className="text-muted text-sm">Gráfico escondido junto com os valores.</p>
          ) : (
            <>
              {stats && everything && (
                <StatRow
                  stats={[
                    {
                      label: "Média por mês, normal",
                      value: money(divideMoney(total, months.length)),
                      note: "se pagarem como no último ano",
                    },
                    {
                      label: "Média por mês, pessimista",
                      value: money(divideMoney(low, months.length)),
                      note: "pelo menor valor em 3 anos",
                    },
                    {
                      label: "Melhor mês",
                      value: money(stats.best.amount),
                      note: formatMonthLong(stats.best.key),
                    },
                  ]}
                />
              )}
              {everything && (
                <div className="flex flex-col gap-2">
                  <h3 className="text-sm font-semibold">De onde vem a projeção normal</h3>
                  <StatRow
                    stats={[
                      {
                        label: "Confirmado",
                        value: money(sum(parts.confirmed)),
                        note: "a data com já passou",
                      },
                      {
                        label: "Anunciado",
                        value: money(sum(parts.announced)),
                        note: "a data com ainda vem; muda se você comprar ou vender",
                      },
                      {
                        label: "Projetado",
                        value: money(sum(parts.projected)),
                        note: "pelo que cada ativo costuma pagar",
                      },
                      {
                        label: "Eventual",
                        value: money(eventual),
                        note: "fora do padrão; não entra na soma",
                      },
                    ]}
                  />
                </div>
              )}
              <ColumnChart
                hidden={hidden}
                heightClass="h-48"
                stacked
                ariaLabel="Proventos esperados nos próximos 12 meses"
                series={[
                  ...series,
                  ...(everything
                    ? [{ name: "Pessimista", colorClass: "bg-ink", kind: "mark" as const }]
                    : []),
                ]}
                markers={everything ? months.map((m) => toChartNumber(m.low)) : undefined}
                extraNames={everything ? ["Total, normal", "Eventual, fora da soma"] : []}
                formatTick={(value) => formatCompactMoney(value, currency, hidden)}
                columns={months.map((m) => ({
                  key: m.month,
                  label: formatMonth(m.month),
                  title: formatMonthLong(m.month),
                  values: series.map((part) => toChartNumber(part.of(m))),
                  texts: [
                    ...series.map((part) => money(part.of(m))),
                    ...(everything ? [money(m.low)] : []),
                  ],
                  extras: everything ? [money(m.expected), money(m.eventual)] : [],
                }))}
              />
            </>
          )}
          <div className="@container">
            <h3 className="font-semibold">Mês a mês</h3>
            <p className="text-muted text-sm">Abra um mês para ver quais ativos pagam.</p>
            <OutlookMonths
              current={current}
              months={months}
              events={upcoming}
              announced={waiting}
              view={view}
              currency={currency}
              hidden={hidden}
            />
          </div>
          <details className="text-sm">
            <summary className="focus-visible:outline-brand flex min-h-11 cursor-pointer items-center font-medium focus-visible:outline-2">
              A conta de cada ativo, por cota
            </summary>
            <div className="mt-2">
              <OutlookAssets
                current={current}
                months={months}
                currency={currency}
                hidden={hidden}
              />
            </div>
          </details>
          <ProjectionCheck months={mine(checked)} currency={currency} hidden={hidden} />
          <details className="text-sm">
            <summary className="focus-visible:outline-brand cursor-pointer font-medium focus-visible:outline-2">
              Como a projeção é feita
            </summary>
            <ul className="text-muted mt-2 flex list-disc flex-col gap-1.5 pl-5">
              <li>
                <strong className="text-ink">Normal:</strong> o que o ativo pagou por cota no mesmo
                mês do último ano, vezes as suas cotas de hoje. Quem paga todo mês e ainda não tem
                um ano de histórico repete o valor do meio dos últimos meses.
              </li>
              <li>
                <strong className="text-ink">Pessimista:</strong> o menor valor por cota num mês dos
                últimos 3 anos, só nos meses em que o ativo costuma pagar.
              </li>
              <li>
                <strong className="text-ink">Eventual:</strong> um mês em que ele só pagou no último
                ano, ou a parte acima do dobro do costume. Fica à parte.
              </li>
              <li>
                <strong className="text-ink">O real toma o lugar da projeção:</strong> valor
                anunciado ou recebido substitui o projetado daquele ativo no mês, para mais ou para
                menos. Se vier menos da metade do projetado, costuma ser só uma parte (um JCP antes
                do dividendo), e a projeção espera o resto.
              </li>
              <li>
                O histórico usado é o que você recebeu, já sem imposto. Um ativo que você tem há
                pouco tempo tem menos meses para comparar.
              </li>
            </ul>
          </details>
        </>
      )}
      {/* Sem histórico não há meses a abrir: os pagamentos marcados vão numa lista. */}
      {!reference && (
        <div className="flex flex-col gap-2">
          <h3 className="font-semibold">Agenda</h3>
          {upcoming.length === 0 ? (
            <p className="text-muted text-sm">
              Nenhum pagamento futuro registrado. A busca na B3 registra os anúncios cuja data com
              já passou.
            </p>
          ) : (
            <ul className="divide-line divide-y text-sm">
              {upcoming.slice(0, MAX_AGENDA).map((e) => (
                <li key={e.id} className="flex flex-wrap justify-between gap-x-3 py-1.5">
                  <span>
                    <span className="tabular-nums">{formatDate(e.pay_date)}</span> ·{" "}
                    <span className="font-medium">{e.ticker}</span>
                  </span>
                  <span className="tabular-nums">{formatMoney(e.amount, currency, hidden)}</span>
                </li>
              ))}
            </ul>
          )}
          {upcoming.length > MAX_AGENDA && (
            <p className="text-muted text-xs">E mais {upcoming.length - MAX_AGENDA} no extrato.</p>
          )}
        </div>
      )}
      {waiting.length > 0 && (
        <details>
          <summary className="focus-visible:outline-brand flex min-h-11 cursor-pointer items-center text-sm font-medium focus-visible:outline-2">
            Anúncios da B3, com a data com de cada um
          </summary>
          <AnnouncedList items={waiting} hidden={hidden} />
        </details>
      )}
    </section>
  );
}
