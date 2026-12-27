"use client";

import Link from "next/link";
import { useCallback, useState } from "react";

import { ColumnChart } from "@/components/charts/column-chart";
import { StatRow } from "@/components/charts/stat-row";
import { SignedMoney } from "@/components/finance";
import { LoadError } from "@/components/load-error";
import { usePortfolio } from "@/components/portfolio-provider";
import {
  BTN_LINK,
  BTN_PRIMARY,
  CARD,
  CARD_TITLE,
  FIELD_BASE,
  KPI_1,
  LABEL,
  SUBTITLE,
} from "@/components/ui";
import { useScopedResource } from "@/components/use-scoped-resource";
import * as api from "@/lib/api";
import { goalCurrent, reportSentences, worthChange } from "@/lib/family-report";
import { currentMonth, monthResult, shiftMonth } from "@/lib/finance";
import {
  formatCompactMoney,
  formatMoney,
  formatMonth,
  formatMonthLong,
  formatShare,
  toChartNumber,
} from "@/lib/format";
import { goalProgress } from "@/lib/goals";
import { whenFree } from "@/lib/when-free";

import { Categories } from "./shared-finance";

const MONTHS = 12;
const GOAL_LABEL: Record<api.GoalKind, string> = {
  net_worth: "Patrimônio líquido",
  passive_income: "Renda passiva por mês",
};

/**
 * O mês da casa numa página (ADR 0047): patrimônio, proventos, metas e gastos. `shareId` nulo é
 * o da própria pessoa; o de outra conta como uma abertura, registrada na conta dela.
 */
export function MonthReport({ shareId, onBack }: { shareId: string | null; onBack?: () => void }) {
  // Abre no mês passado, o último que já fechou.
  const [month, setMonth] = useState(() => shiftMonth(currentMonth(), -1));
  const load = useCallback(
    () => whenFree(() => api.getFamilyReport(shareId, month)),
    [shareId, month],
  );
  const { state, reload } = useScopedResource(load, month);
  const months = Array.from({ length: MONTHS }, (_, i) => shiftMonth(currentMonth(), -i));

  return (
    <div className="flex max-w-3xl flex-col gap-5">
      <h1 className="sr-only print:not-sr-only print:text-xl print:font-semibold">
        Relatório de {formatMonthLong(month)}
      </h1>
      <div className="flex flex-col gap-3 print:hidden">
        {onBack ? (
          <button type="button" onClick={onBack} className={`${BTN_LINK} self-start`}>
            Voltar para Família
          </button>
        ) : (
          <Link href="/familia" className={`${BTN_LINK} self-start`}>
            Voltar para Família
          </Link>
        )}
        <div className="flex flex-wrap items-end justify-between gap-3">
          <label className={LABEL}>
            Mês
            <select
              value={month}
              onChange={(event) => setMonth(event.target.value)}
              disabled={state.kind === "loading"}
              className={FIELD_BASE}
            >
              {months.map((item) => (
                <option key={item} value={item}>
                  {formatMonthLong(item)}
                </option>
              ))}
            </select>
          </label>
          <button
            type="button"
            onClick={() => window.print()}
            disabled={state.kind !== "ready"}
            className={BTN_PRIMARY}
          >
            Imprimir ou salvar em PDF
          </button>
        </div>
      </div>
      {state.kind === "loading" && (
        <div role="status" aria-label="Montando o relatório" className="animate-pulse">
          <div className="bg-surface h-96 rounded-2xl" />
        </div>
      )}
      {state.kind === "error" && <LoadError message={state.message} onRetry={reload} />}
      {state.kind === "ready" && <ReportContent report={state.data} />}
    </div>
  );
}

export function ReportContent({ report }: { report: api.FamilyReport }) {
  const { hidden } = usePortfolio();
  const running = report.month === currentMonth();
  return (
    <>
      {report.owner_email && (
        <p className="text-muted text-sm break-words">
          Carteira “{report.portfolio_name}”, de {report.owner_email} · só para ver
        </p>
      )}
      <Words sentences={reportSentences(report, running, (v) => formatMoney(v, "BRL", hidden))} />
      <Worth report={report} running={running} hidden={hidden} />
      <Income report={report} running={running} hidden={hidden} />
      <Goals report={report} hidden={hidden} />
      {report.finance ? (
        <Finance data={report.finance} hidden={hidden} />
      ) : (
        <p className="text-muted text-sm">
          Contas e gastos não entram: esta pessoa não compartilhou os totais de Finanças.
        </p>
      )}
    </>
  );
}

function Words({ sentences }: { sentences: string[] }) {
  if (sentences.length === 0) return null;
  return (
    <section aria-labelledby="relatorio-resumo" className={CARD}>
      <h2 id="relatorio-resumo" className={CARD_TITLE}>
        O mês em poucas palavras
      </h2>
      <ul className="flex flex-col gap-1.5 text-sm">
        {sentences.map((sentence) => (
          <li key={sentence}>{sentence}</li>
        ))}
      </ul>
    </section>
  );
}

const compact = (value: number) => formatCompactMoney(value, "BRL", false);

/** Os últimos meses em colunas; com menos de três, uma coluna sozinha não diz nada. */
function Evolution({
  points,
  name,
  hidden,
  footer,
}: {
  points: { month: string; value: string }[];
  name: string;
  hidden: boolean;
  footer?: { total: number[]; mean: number[] };
}) {
  if (points.length < 3) return null;
  // No papel, o relatório cabe numa página: as frases do topo já trazem a comparação.
  return (
    <div className="print:hidden">
      <ColumnChart
        hidden={hidden}
        heightClass="h-40"
        compare
        footer={footer}
        ariaLabel={`${name} por mês, em reais`}
        series={[{ name, colorClass: "bg-series-1" }]}
        formatTick={compact}
        columns={points.map((point) => ({
          key: point.month,
          label: formatMonth(point.month),
          title: formatMonthLong(point.month),
          values: [toChartNumber(point.value)],
          texts: [formatMoney(point.value, "BRL", hidden)],
        }))}
      />
    </div>
  );
}

type Part = { report: api.FamilyReport; running: boolean; hidden: boolean };

function Worth({ report, running, hidden }: Part) {
  const { worth } = report;
  const change = worthChange(report);
  const money = (value: string | null) =>
    value === null ? "—" : formatMoney(value, "BRL", hidden);
  return (
    <section aria-labelledby="relatorio-patrimonio" className={CARD}>
      <div>
        <h2 id="relatorio-patrimonio" className={CARD_TITLE}>
          {running ? "Patrimônio hoje" : "Patrimônio no fim do mês"}
        </h2>
        <p className={SUBTITLE}>
          Investimentos pelo que foi pago e pelo último saldo informado, sem a cotação do dia.
          {report.has_dollars && " O que está em dólar fica fora desta soma."}
        </p>
      </div>
      {worth === null ? (
        <p className="text-muted text-sm">Nada registrado até este mês.</p>
      ) : (
        <>
          <p className={KPI_1}>{money(worth.total)}</p>
          {change !== null && (
            <p className="text-sm">
              Desde o mês anterior:{" "}
              <SignedMoney
                amount={change}
                currency="BRL"
                hidden={hidden}
                gainLabel="subiu"
                lossLabel="caiu"
              />
            </p>
          )}
          <StatRow
            stats={[
              { label: "Bolsa, pelo que foi pago", value: money(worth.stocks) },
              { label: "Renda fixa e outros", value: money(worth.holdings) },
              ...(worth.accounts === null
                ? []
                : [
                    { label: "Contas", value: money(worth.accounts) },
                    { label: "Cartões", value: money(worth.cards) },
                  ]),
            ]}
          />
          <Evolution
            name="Patrimônio"
            hidden={hidden}
            points={report.history.flatMap((p) =>
              p.worth === null ? [] : [{ month: p.month, value: p.worth }],
            )}
          />
        </>
      )}
    </section>
  );
}

function Income({ report, running, hidden }: Part) {
  return (
    <section aria-labelledby="relatorio-proventos" className={CARD}>
      <h2 id="relatorio-proventos" className={CARD_TITLE}>
        Proventos do mês
      </h2>
      {report.income.length === 0 ? (
        <p className="text-muted text-sm">Nenhum provento neste mês.</p>
      ) : (
        <>
          <p className={KPI_1}>
            {report.income.map((i) => formatMoney(i.amount, i.currency, hidden)).join(" + ")}
          </p>
          {running && <p className={SUBTITLE}>Inclui o que ainda vai cair até o fim do mês.</p>}
        </>
      )}
      {report.history.some((p) => toChartNumber(p.income) > 0) && (
        <Evolution
          name="Proventos"
          hidden={hidden}
          footer={{ total: [0], mean: [0] }}
          points={report.history.map((p) => ({ month: p.month, value: p.income }))}
        />
      )}
    </section>
  );
}

function Goals({ report, hidden }: Omit<Part, "running">) {
  if (report.goals.length === 0) return null;
  return (
    <section aria-labelledby="relatorio-metas" className={CARD}>
      <h2 id="relatorio-metas" className={CARD_TITLE}>
        Metas
      </h2>
      <ul className="flex flex-col gap-4 text-sm">
        {report.goals.map((goal) => {
          const have = goalCurrent(goal.kind, report);
          const progress =
            have === null ? null : goalProgress(have, goal.target, goal.target_month, report.month);
          return (
            <li key={goal.kind} className="flex flex-col gap-1.5">
              <p className="flex flex-wrap items-baseline justify-between gap-x-3">
                <span className="font-semibold">{GOAL_LABEL[goal.kind]}</span>
                <span className="tabular-nums">
                  {formatMoney(goal.target, "BRL", hidden)}
                  {goal.target_month && ` até ${formatMonthLong(goal.target_month)}`}
                </span>
              </p>
              {progress && !hidden && (
                <>
                  <span aria-hidden="true" className="bg-mist h-2 overflow-hidden rounded-full">
                    <span
                      className="bg-brand block h-full rounded-full"
                      style={{ width: `${Math.min(Number(progress.pct), 100)}%` }}
                    />
                  </span>
                  <p className="text-muted">
                    {progress.reached
                      ? "Meta alcançada."
                      : `${formatShare(progress.pct)} · faltam ${formatMoney(progress.missing, "BRL", false)}`}
                  </p>
                </>
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
}

function Finance({ data, hidden }: { data: api.SharedFinance; hidden: boolean }) {
  const result = monthResult(data.flows, data.month, "BRL");
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  return (
    <>
      <section aria-labelledby="relatorio-mes" className={CARD}>
        <h2 id="relatorio-mes" className={CARD_TITLE}>
          Entradas e gastos
        </h2>
        {result ? (
          <StatRow
            stats={[
              { label: "Entrou", value: money(result.income) },
              { label: "Saiu", value: money(result.expense) },
              {
                label: result.net.startsWith("-") ? "Faltou" : "Sobrou",
                value: (
                  <SignedMoney
                    amount={result.net}
                    currency="BRL"
                    hidden={hidden}
                    gainLabel="sobrou"
                    lossLabel="faltou"
                  />
                ),
              },
            ]}
          />
        ) : (
          <p className="text-muted text-sm">Nada registrado em reais neste mês.</p>
        )}
      </section>
      <Categories title="Gastos por categoria" kind="expense" data={data} currency="BRL" />
    </>
  );
}
