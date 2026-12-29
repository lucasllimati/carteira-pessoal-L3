"use client";

import { useCallback, useState } from "react";

import { LoadError } from "@/components/load-error";
import { BTN_LINK, BTN_PRIMARY, CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { percentOf, subtractMoney, sumMoney } from "@/lib/decimal";
import { currentMonth, type FinanceCategory } from "@/lib/finance";
import { fixedCosts } from "@/lib/fixed-costs";
import { formatDate, formatMoney, formatMonthLong, isNegative, toChartNumber } from "@/lib/format";

import type { OpenEntries, TabName } from "./finance-view";
import { FixedCostsCard } from "./fixed-costs-card";
import { dayAmount, heat, MonthCalendar, SpendingHistory } from "./history";
import { MovedMoneyCard } from "./moved-money-card";
import { PersonalInflationCard } from "./personal-inflation";
import { Segmented } from "@/components/segmented";

const WEEKDAYS = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo"];
const SHORT_LIST = 8;

/**
 * Tendências (ideias B5, B6, C4 e C6): se a renda a mais virou gasto, a inflação pessoal, o mês e o ano contra o mesmo
 * período do ano passado e em que dias o dinheiro sai. Só contas em reais.
 */
export function TrendsTab({
  month,
  accounts,
  categories,
  hidden,
  onChanged,
  onOpen,
  onEntries,
}: {
  month: string;
  accounts: api.FinanceAccount[];
  categories: FinanceCategory[];
  hidden: boolean;
  onChanged: () => Promise<void>;
  onOpen: (tab: TabName) => void;
  onEntries: OpenEntries;
}) {
  const load = useCallback(async () => {
    const [data, summary, recurring, inflation] = await Promise.all([
      api.getFinanceTrends(month),
      // Nem estes nem a inflação derrubam a aba: sem resposta, o cartão só não aparece.
      api.getFinanceSummary(month).catch(() => null),
      api.listRecurring().catch(() => null),
      api.getPersonalInflation().catch(() => undefined),
    ]);
    const costs =
      summary && recurring && recurring.length > 0
        ? fixedCosts({ ...summary, recurring, month, current: currentMonth() })
        : null;
    return { ...data, inflation, costs, summary };
  }, [month]);
  const trends = useResource(load);
  if (trends.state.kind === "loading") {
    return (
      <div role="status" className="bg-surface h-dvh animate-pulse rounded-2xl">
        <span className="sr-only">Carregando as tendências…</span>
      </div>
    );
  }
  if (trends.state.kind === "error") {
    return <LoadError message={trends.state.message} onRetry={trends.reload} />;
  }
  const data = trends.state.data;
  // O que vale com qualquer histórico: vinha no Resumo e deixava ele comprido.
  const always = (
    <>
      <MonthCalendar month={month} hidden={hidden} onEntries={onEntries} />
      <SpendingHistory
        month={month}
        categories={categories}
        incomplete={data.summary?.incomplete ?? []}
        hidden={hidden}
        onEntries={onEntries}
      />
      <MovedMoneyCard
        month={month}
        categories={categories}
        accounts={accounts}
        totals={data.summary?.totals ?? []}
        hidden={hidden}
        onChanged={onChanged}
      />
    </>
  );
  if (!data.costs && nothingToCompare(data, data.inflation))
    return (
      <div className="flex flex-col gap-6">
        <NoTrends onOpen={onOpen} />
        {always}
      </div>
    );
  return (
    <div className="flex flex-col gap-6">
      {data.costs && <FixedCostsCard costs={data.costs} month={month} hidden={hidden} />}
      <LifestyleCard trend={data.lifestyle} hidden={hidden} />
      {data.inflation !== undefined && (
        <PersonalInflationCard data={data.inflation} categories={categories} hidden={hidden} />
      )}
      <YearOverYear month={data.month} year={data.year} categories={categories} hidden={hidden} />
      <RhythmCard rhythm={data.rhythm} hidden={hidden} />
      {always}
    </div>
  );
}

/** Nenhum dos cartões teria número: quatro avisos seguidos de "falta dado" só confundem. */
export function nothingToCompare(
  data: api.FinanceTrends,
  inflation: api.PersonalInflation | null | undefined,
): boolean {
  const compared = [data.month, data.year].some((p) => p.rows.some((r) => r.before !== "0.00"));
  return !data.lifestyle && !data.rhythm && !inflation && !compared;
}

export function NoTrends({ onOpen }: { onOpen: (tab: TabName) => void }) {
  return (
    <section aria-labelledby="fin-no-trends" className={CARD}>
      <div>
        <h2 id="fin-no-trends" className={CARD_TITLE}>
          Ainda não há o que comparar
        </h2>
        <p className={SUBTITLE}>
          Com 3 meses de gastos, você vê em que dias gasta mais. Com o ano passado também, vê se o
          gasto subiu junto com a renda e com a inflação.
        </p>
      </div>
      <button
        type="button"
        onClick={() => onOpen("import")}
        className={`${BTN_PRIMARY} self-start`}
      >
        Importar extratos antigos
      </button>
    </section>
  );
}

/** O que os números dizem, em uma frase. */
function verdictText(trend: api.LifestyleTrend): string {
  const share = percentOf(
    subtractMoney(trend.expense_now, trend.expense_before),
    subtractMoney(trend.income_now, trend.income_before),
    0,
  );
  switch (trend.verdict) {
    case "absorbed":
      return toChartNumber(share ?? "0") >= 100
        ? "Entrou mais, e o gasto subiu tanto quanto a renda ou mais: o aumento não virou sobra."
        : `Entrou mais, e ${share}% do aumento virou gasto.`;
    case "saved":
      return "Entrou mais, e a maior parte do aumento ficou com você.";
    case "spending_up":
      return "O gasto subiu sem a renda subir junto.";
    case "income_down":
      return isNegative(subtractMoney(trend.income_now, trend.expense_now))
        ? "A renda caiu, e o gasto está maior do que ela."
        : "A renda caiu. Compare o quanto o gasto acompanhou.";
    case "spending_down":
      return "O gasto caiu, com a renda parecida.";
    case "steady":
      return "Renda e gasto sem mudança que chame a atenção.";
  }
}

export function LifestyleCard({
  trend,
  hidden,
}: {
  trend: api.LifestyleTrend | null;
  hidden: boolean;
}) {
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  const rows = trend && [
    { label: "Entrou", before: trend.income_before, now: trend.income_now },
    { label: "Saiu", before: trend.expense_before, now: trend.expense_now },
    {
      label: "Sobrou",
      before: subtractMoney(trend.income_before, trend.expense_before),
      now: subtractMoney(trend.income_now, trend.expense_now),
    },
  ];
  return (
    <section aria-labelledby="fin-lifestyle" className={CARD}>
      <div>
        <h2 id="fin-lifestyle" className={CARD_TITLE}>
          Renda e estilo de vida
        </h2>
        <p className={SUBTITLE}>
          {trend
            ? `Média por mês, de ${formatMonthLong(trend.first)} a ${formatMonthLong(trend.last)}, contra os mesmos ${trend.months} meses do ano anterior.`
            : "Quando a renda sobe, o gasto sobe junto?"}
        </p>
      </div>
      {!trend || !rows ? (
        <p className="text-muted text-sm">
          Para comparar, faltam lançamentos: são precisos pelo menos 3 meses fechados seguidos e os
          mesmos meses do ano anterior. Importar extratos antigos resolve.
        </p>
      ) : (
        <>
          {!hidden && <p className="font-medium">{verdictText(trend)}</p>}
          <table className="w-full text-sm tabular-nums">
            <caption className="sr-only">Média por mês, em reais</caption>
            <thead className="text-muted">
              <tr>
                <td />
                <th scope="col" className="py-1 text-right font-medium">
                  Ano anterior
                </th>
                <th scope="col" className="py-1 text-right font-medium">
                  Agora
                </th>
              </tr>
            </thead>
            <tbody className="divide-line divide-y">
              {rows.map((row) => (
                <tr key={row.label}>
                  <th scope="row" className="py-2 text-left font-medium">
                    {row.label}
                  </th>
                  <td className="py-2 text-right">{money(row.before)}</td>
                  <td className="py-2 text-right font-semibold">{money(row.now)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </section>
  );
}

/** "R$ 40,00 a mais (67%)", "igual" ou, oculto, só os pontos. */
function changeText(now: string, before: string, hidden: boolean): string {
  if (hidden) return formatMoney("0.00", "BRL", true);
  const diff = subtractMoney(now, before);
  if (diff === "0.00") return "igual";
  const less = isNegative(diff);
  const size = less ? subtractMoney("0.00", diff) : diff;
  const share = toChartNumber(before) > 0 ? percentOf(size, before, 0) : null;
  return `${formatMoney(size, "BRL")} a ${less ? "menos" : "mais"}${share === null ? "" : ` (${share}%)`}`;
}

export function YearOverYear({
  month,
  year,
  categories,
  hidden,
}: {
  month: api.PeriodComparison;
  year: api.PeriodComparison;
  categories: FinanceCategory[];
  hidden: boolean;
}) {
  const [span, setSpan] = useState<"month" | "year">("month");
  const shown = span === "month" ? month : year;
  const hasBefore = shown.rows.some((r) => r.before !== "0.00");
  return (
    <section aria-labelledby="fin-yoy" className={CARD}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id="fin-yoy" className={CARD_TITLE}>
            Contra o ano passado
          </h2>
          <p className={SUBTITLE}>
            De {formatDate(shown.start)} a {formatDate(shown.end)}, contra{" "}
            {formatDate(shown.before_start)} a {formatDate(shown.before_end)}. A maior diferença vem
            primeiro.
          </p>
        </div>
        <Segmented
          label="Período"
          value={span}
          onChange={setSpan}
          options={[
            { value: "month", label: "Mês" },
            { value: "year", label: "Ano até aqui" },
          ]}
        />
      </div>
      {!hasBefore ? (
        <p className="text-muted text-sm">
          Sem lançamentos nesse período do ano passado para comparar.
        </p>
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          {(["expense", "income"] as const).map((kind) => (
            <Changes
              key={`${span}-${kind}`}
              title={kind === "expense" ? "Gastos" : "Receitas"}
              rows={shown.rows.filter((r) => r.kind === kind)}
              categories={categories}
              hidden={hidden}
            />
          ))}
        </div>
      )}
    </section>
  );
}

function Changes({
  title,
  rows,
  categories,
  hidden,
}: {
  title: string;
  rows: api.CategoryChange[];
  categories: FinanceCategory[];
  hidden: boolean;
}) {
  const [all, setAll] = useState(false);
  if (rows.length === 0) return null;
  const names = new Map(categories.map((c) => [c.id, c.name]));
  const now = sumMoney(rows.map((r) => r.now));
  const before = sumMoney(rows.map((r) => r.before));
  const pair = (a: string, b: string) =>
    `${formatMoney(a, "BRL", hidden)} agora, ${formatMoney(b, "BRL", hidden)} antes`;
  return (
    <div>
      <h3 className="font-semibold">
        {title}: {changeText(now, before, hidden)}
      </h3>
      <p className="text-muted text-sm tabular-nums">{pair(now, before)}</p>
      <ul className="divide-line mt-2 flex flex-col divide-y text-sm">
        {(all ? rows : rows.slice(0, SHORT_LIST)).map((row) => (
          <li key={row.category_id ?? "none"} className="py-2">
            <p className="flex flex-wrap justify-between gap-x-3">
              <span className="font-medium">
                {row.category_id === null
                  ? "Sem categoria"
                  : (names.get(row.category_id) ?? "Categoria")}
              </span>
              <span className="tabular-nums">{changeText(row.now, row.before, hidden)}</span>
            </p>
            <p className="text-muted tabular-nums">{pair(row.now, row.before)}</p>
          </li>
        ))}
      </ul>
      {rows.length > SHORT_LIST && (
        <button type="button" aria-expanded={all} onClick={() => setAll(!all)} className={BTN_LINK}>
          {all ? "Ver só as maiores" : `Ver todas (${rows.length})`}
        </button>
      )}
    </div>
  );
}

/** Em que dias o dinheiro sai: média por dia da semana (barras) e por dia do mês (tons). */
export function RhythmCard({ rhythm, hidden }: { rhythm: api.Rhythm | null; hidden: boolean }) {
  if (!rhythm) {
    return (
      <section aria-labelledby="fin-rhythm" className={CARD}>
        <h2 id="fin-rhythm" className={CARD_TITLE}>
          Em que dias você gasta
        </h2>
        <p className="text-muted text-sm">Aparece com pelo menos 3 meses fechados com gastos.</p>
      </section>
    );
  }
  const top = Math.max(...rhythm.weekdays.map(toChartNumber));
  const topDay = Math.max(...rhythm.days.map(toChartNumber));
  return (
    <section aria-labelledby="fin-rhythm" className={CARD}>
      <div>
        <h2 id="fin-rhythm" className={CARD_TITLE}>
          Em que dias você gasta
        </h2>
        <p className={SUBTITLE}>
          Gasto médio de cada dia nos últimos {rhythm.months} meses fechados, em reais. Conta fixa
          grande, como o aluguel, pesa no dia em que vence.
        </p>
      </div>
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div>
          <h3 className="mb-2 font-semibold">Dia da semana</h3>
          <ul className="flex flex-col gap-2.5 text-sm">
            {rhythm.weekdays.map((value, i) => (
              <li key={WEEKDAYS[i]} className="flex flex-col gap-1">
                <p className="flex justify-between gap-3">
                  <span>{WEEKDAYS[i]}</span>
                  <span className="tabular-nums">{formatMoney(value, "BRL", hidden)}</span>
                </p>
                <div aria-hidden="true" className="bg-mist h-2 overflow-hidden rounded-full">
                  <div
                    className="bg-series-2 h-full rounded-full"
                    style={{
                      width: `${hidden || top <= 0 ? 0 : (toChartNumber(value) / top) * 100}%`,
                    }}
                  />
                </div>
              </li>
            ))}
          </ul>
        </div>
        <div>
          <h3 className="mb-2 font-semibold">Dia do mês</h3>
          <ol className="grid grid-cols-7 gap-0.5 text-xs">
            {rhythm.days.map((value, i) => {
              const tone = heat(value, topDay, hidden);
              return (
                <li
                  key={i}
                  style={tone}
                  className="border-line min-h-12 min-w-0 rounded-md border p-1 tabular-nums"
                >
                  <span className={`block ${tone ? "text-ink" : "text-muted"}`}>
                    <span className="sr-only">Dia </span>
                    {i + 1}
                  </span>
                  {value !== "0.00" && (
                    <span className="block leading-tight font-medium">
                      <span className="sr-only">: </span>
                      {dayAmount(value, hidden)}
                    </span>
                  )}
                </li>
              );
            })}
          </ol>
        </div>
      </div>
    </section>
  );
}
