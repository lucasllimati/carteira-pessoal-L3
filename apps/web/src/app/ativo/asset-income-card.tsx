"use client";

import Link from "next/link";
import { useMemo, useState } from "react";

import { Pulse } from "@/components/card";
import { ColumnChart } from "@/components/charts/column-chart";
import { StatRow, type Stat } from "@/components/charts/stat-row";
import { KIND_LABEL } from "@/components/income-form";
import { LoadError } from "@/components/load-error";
import { CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import type { IncomeKind } from "@/lib/api";
import { assetIncome, type KindAmounts } from "@/lib/asset-income";
import { count, pick } from "@/lib/plural";
import { partsText } from "@/lib/income-groups";
import { sumMoney } from "@/lib/decimal";
import {
  formatCompactMoney,
  formatDate,
  formatMoney,
  formatMonth,
  formatMonthLong,
  formatPercent,
  formatPrice,
  toChartNumber,
} from "@/lib/format";
import { todayIso } from "@/lib/forms";

/** Cor fixa por tipo, a mesma da análise de proventos (a cor segue o tipo, nunca a posição). */
const KIND_COLOR: Record<IncomeKind, string> = {
  dividendo: "bg-[var(--cat-1)]",
  jcp: "bg-[var(--cat-2)]",
  rendimento: "bg-[var(--cat-3)]",
  outro: "bg-[var(--cat-other)]",
};
const CHART_MONTHS = 24;
const TABLE_MONTHS = 12;
const CELL = "px-3 py-2";
const NUM = `${CELL} text-right tabular-nums whitespace-nowrap`;
const TOGGLE =
  "text-brand focus-visible:outline-brand inline-flex min-h-11 items-center self-start rounded-sm text-sm font-semibold hover:underline focus-visible:outline-2";

/**
 * Proventos de um ativo: quanto pagou mês a mês, separado por tipo (dividendo, JCP,
 * rendimento), o total de cada ano, o yield on cost dos últimos 12 meses e o que ainda vai
 * cair (estimado na carteira ou só anunciado na B3).
 */
export function AssetIncomeCard({ ticker, hidden }: { ticker: string; hidden: boolean }) {
  const income = useResource(api.getIncome);

  return (
    <section aria-labelledby="proventos-ativo" className={`${CARD} min-w-0`}>
      <div>
        <h2 id="proventos-ativo" className={CARD_TITLE}>
          Proventos
        </h2>
        <p className={SUBTITLE}>
          Mês a mês por tipo, pela data de pagamento. Para editar um provento (inclusive a data
          com), use &quot;Editar&quot; no histórico abaixo ou a tela{" "}
          <Link href="/proventos" className="text-brand font-semibold underline">
            Proventos
          </Link>
          .
        </p>
      </div>
      {income.state.kind === "loading" && (
        <Pulse label="Carregando os proventos…" className="bg-mist h-56 rounded-xl" />
      )}
      {income.state.kind === "error" && (
        <LoadError message={income.state.message} onRetry={income.reload} />
      )}
      {income.state.kind === "ready" && (
        <IncomeBody data={income.state.data} ticker={ticker} hidden={hidden} />
      )}
    </section>
  );
}

function IncomeBody({
  data,
  ticker,
  hidden,
}: {
  data: api.IncomeOverview;
  ticker: string;
  hidden: boolean;
}) {
  const today = todayIso();
  const summary = data.tickers.find((item) => item.ticker === ticker);
  // Recibos e direitos ligados (HGLG13 no HGLG11): o rendimento pro rata da subscrição.
  const parts = summary?.parts;
  const result = useMemo(() => {
    const linked = (data.tickers.find((item) => item.ticker === ticker)?.parts ?? [])
      .map((part) => part.ticker)
      .filter((code) => code !== ticker);
    return assetIncome(data.events, data.announced, ticker, today, linked);
  }, [data, ticker, today]);
  const [allMonths, setAllMonths] = useState(false);
  const { currency, months, years, kinds, upcoming, announced } = result;
  const money = (value: string) => formatMoney(value, currency, hidden);
  const fromLinked = partsText(ticker, parts, money);

  if (months.length === 0 && upcoming.length === 0 && announced.length === 0) {
    return (
      <p className="text-muted text-sm">
        Nenhum provento deste ativo ainda. Eles chegam pelo extrato da B3, pelos anúncios ou pelo
        lançamento manual em Proventos.
      </p>
    );
  }

  const stats: Stat[] = [
    {
      label: "Total recebido",
      value: money(result.total),
      note: fromLinked ? `${fromLinked} (subscrição)` : undefined,
    },
    ...(summary
      ? [
          { label: "Últimos 12 meses", value: money(summary.last_12_months) },
          {
            label: "Yield on cost (12 meses)",
            value: summary.yield_on_cost ? formatPercent(summary.yield_on_cost, hidden) : "—",
            note: summary.yield_on_cost
              ? "sobre o custo de hoje"
              : "sem posição ou sem proventos em 12 meses",
          },
        ]
      : []),
    {
      label: "A receber",
      value: money(sumMoney(upcoming.map((event) => event.amount))),
      note:
        upcoming.length > 0
          ? `${count(upcoming.length, "pagamento")} ${pick(upcoming.length, "previsto", "previstos")}`
          : undefined,
    },
  ];
  const shownKinds = kinds.length > 0 ? kinds : (["dividendo"] as IncomeKind[]);
  const recent = months.slice(-CHART_MONTHS);
  const paidMonths = [...months].reverse().filter((month) => month.total !== "0.00");
  const tableMonths = allMonths ? paidMonths : paidMonths.slice(0, TABLE_MONTHS);

  return (
    <div className="flex flex-col gap-5">
      <StatRow stats={stats} />

      {recent.length > 0 && (
        <ColumnChart
          table={false}
          hidden={hidden}
          stacked={shownKinds.length > 1}
          compare
          ariaLabel={`Proventos de ${ticker} por mês e por tipo, em ${currency === "BRL" ? "reais" : "dólares"}`}
          series={shownKinds.map((kind) => ({
            name: KIND_LABEL[kind],
            colorClass: KIND_COLOR[kind],
          }))}
          extraNames={shownKinds.length > 1 ? ["Total do mês"] : []}
          formatTick={(value) => formatCompactMoney(value, currency, hidden)}
          columns={recent.map((month) => ({
            key: month.month,
            label: formatMonth(month.month),
            title: formatMonthLong(month.month),
            values: shownKinds.map((kind) => toChartNumber(month.byKind[kind])),
            texts: shownKinds.map((kind) => money(month.byKind[kind])),
            extras: shownKinds.length > 1 ? [money(month.total)] : [],
          }))}
        />
      )}

      {years.length > 0 && (
        <KindTable
          caption={`Proventos de ${ticker} por ano e por tipo`}
          first="Ano"
          kinds={shownKinds}
          money={money}
          rows={years.map((year) => ({ key: year.year, label: year.year, ...year }))}
        />
      )}

      {paidMonths.length > 0 && (
        <div className="flex flex-col gap-2">
          <h3 className="text-sm font-semibold">Mês a mês</h3>
          <KindTable
            caption={`Proventos de ${ticker} por mês e por tipo, do mais novo ao mais antigo`}
            first="Mês"
            kinds={shownKinds}
            money={money}
            rows={tableMonths.map((month) => ({
              key: month.month,
              label: formatMonthLong(month.month),
              ...month,
            }))}
          />
          {paidMonths.length > TABLE_MONTHS && (
            <button
              type="button"
              aria-expanded={allMonths}
              onClick={() => setAllMonths((value) => !value)}
              className={TOGGLE}
            >
              {allMonths
                ? `Mostrar só os ${TABLE_MONTHS} mais recentes`
                : `Mostrar todos os ${paidMonths.length} meses com pagamento`}
            </button>
          )}
        </div>
      )}

      {(upcoming.length > 0 || announced.length > 0) && (
        <div className="flex flex-col gap-2">
          <h3 className="text-sm font-semibold">A receber</h3>
          <ul className="flex flex-col gap-1 text-sm">
            {upcoming.map((event) => (
              <li key={event.id} className="flex flex-wrap justify-between gap-x-4">
                <span>
                  {formatDate(event.pay_date)} · {KIND_LABEL[event.kind]}
                  {event.source === "auto" && <span className="text-muted"> · estimado</span>}
                </span>
                <span className="tabular-nums">{money(event.amount)}</span>
              </li>
            ))}
            {announced.map((item) => (
              <li
                key={`${item.kind}-${item.pay_date}-${item.com_date}`}
                className="flex flex-wrap justify-between gap-x-4"
              >
                <span>
                  {formatDate(item.pay_date)} · {KIND_LABEL[item.kind]}
                  <span className="text-muted">
                    {" "}
                    · anunciado na B3, {hidden ? "••••" : formatPrice(item.rate, "BRL")} por papel
                  </span>
                </span>
                <span className="tabular-nums">
                  {item.amount ? formatMoney(item.amount, "BRL", hidden) : "—"}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

function KindTable({
  caption,
  first,
  kinds,
  rows,
  money,
}: {
  caption: string;
  first: string;
  kinds: IncomeKind[];
  rows: { key: string; label: string; byKind: KindAmounts; total: string }[];
  money: (value: string) => string;
}) {
  return (
    <div
      role="region"
      tabIndex={0}
      aria-label={caption}
      className="border-line focus-visible:outline-brand relative overflow-x-auto rounded-xl border focus-visible:outline-2"
    >
      <table className="w-full text-sm">
        <caption className="sr-only">{caption}</caption>
        <thead className="bg-mist text-muted text-left text-xs">
          <tr>
            <th scope="col" className={CELL}>
              {first}
            </th>
            {kinds.length > 1 &&
              kinds.map((kind) => (
                <th key={kind} scope="col" className={`${CELL} text-right`}>
                  {KIND_LABEL[kind]}
                </th>
              ))}
            <th scope="col" className={`${CELL} text-right`}>
              Total
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.key} className="border-line border-t">
              <th scope="row" className={`${CELL} text-left font-normal whitespace-nowrap`}>
                {row.label}
              </th>
              {kinds.length > 1 &&
                kinds.map((kind) => (
                  <td key={kind} className={NUM}>
                    {row.byKind[kind] === "0.00" ? "—" : money(row.byKind[kind])}
                  </td>
                ))}
              <td className={`${NUM} font-semibold`}>{money(row.total)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
