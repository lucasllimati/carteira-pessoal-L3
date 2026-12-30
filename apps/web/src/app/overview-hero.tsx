"use client";

import { MoneyFilter } from "@/components/currency-switch";
import { SignedMoney, SignedPercent } from "@/components/finance";
import { PendingCostNote } from "@/components/pending-cost-note";
import { TermHint } from "@/components/term-hint";
import { KPI_2, KPI_LABEL, TILE } from "@/components/ui";
import type { MoneyView } from "@/components/use-money-view";
import type { CurrencySummary, Holding, PortfolioReturns, Position, ValuePoint } from "@/lib/api";
import { lastMonths } from "@/lib/analysis";
import { formatDate, formatMoney, formatPercent } from "@/lib/format";
import { returnOver } from "@/lib/growth";
import { balanceDates } from "@/lib/holdings";
import { averageNote } from "@/lib/income-story";
import { count } from "@/lib/plural";
import { sparkPoints } from "@/lib/price-trend";

/**
 * O número principal. Sempre com as mesmas linhas e as mesmas quatro colunas, para trocar de
 * Tudo para Reais ou Dólares sem a tela mudar de altura; ao fundo, a bolsa em 12 meses.
 */
export function Hero({
  summary,
  positions,
  holdings,
  view,
  hidden,
  hasMarket,
  points,
}: {
  summary: CurrencySummary;
  positions: Position[];
  holdings: Holding[];
  view: MoneyView;
  hidden: boolean;
  hasMarket: boolean;
  /** A série da Evolução; vazia enquanto não chega ou sem cotações. */
  points: ValuePoint[];
}) {
  const { currency } = summary;
  const money = (value: string) => formatMoney(value, currency, hidden);
  const balance = balanceDates(
    holdings.filter((h) => h.currency === currency && !h.is_emergency_reserve),
  );
  const facts = [
    {
      label: "Na bolsa",
      value: money(summary.current_value),
      note: hasMarket ? "a preço de hoje" : "a preço de custo",
    },
    {
      label: "Renda fixa e outros",
      value: money(summary.holdings_value),
      note: balance ?? "último saldo informado",
    },
    { label: "Valor aplicado (custo)", value: money(summary.total_cost), note: "o que você pagou" },
    {
      label: "Lucro nas vendas",
      value: (
        <SignedMoney amount={summary.realized_profit} currency={currency} hidden={hidden} onPanel />
      ),
      note: "do que já vendeu",
    },
  ];
  return (
    <section
      aria-labelledby="patrimonio"
      className="bg-panel text-on-panel relative isolate overflow-hidden rounded-[28px] px-6 pt-6 pb-7 sm:px-9 sm:pt-8 sm:pb-8"
    >
      {!hidden && hasMarket && <Backdrop points={points} />}
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-center gap-1.5">
          <h1 id="patrimonio" className="text-on-panel-muted font-medium">
            Investido hoje
          </h1>
          <TermHint term="Investido hoje" className="text-on-panel-muted" />
        </div>
        <MoneyFilter view={view} tone="panel" align="end" steady />
      </div>
      <p className="font-display mt-2 text-[clamp(2.4rem,8vw,4.25rem)] leading-none font-semibold whitespace-nowrap tabular-nums">
        {money(summary.net_worth)}
      </p>
      <p className="text-on-panel-muted mt-3 text-sm">
        Bolsa, renda fixa e outros. A reserva de emergência fica fora.
        {hasMarket &&
          summary.positions_without_quote > 0 &&
          ` ${count(summary.positions_without_quote, "ativo sem cotação entra", "ativos sem cotação entram")} pelo custo.`}
        <PendingCostNote positions={positions} currency={currency} />
      </p>
      <dl className="border-panel-line mt-6 grid grid-cols-2 gap-x-6 gap-y-5 border-t pt-5 lg:grid-cols-4">
        {facts.map((fact) => (
          <div key={fact.label} className="flex min-w-0 flex-col gap-0.5">
            <dt className="text-on-panel-muted text-sm">{fact.label}</dt>
            <dd className="text-lg font-semibold tabular-nums">{fact.value}</dd>
            {/* Duas linhas no celular: a nota da renda fixa varia com a moeda. */}
            <dd className="text-on-panel-muted min-h-8 text-xs sm:min-h-0">{fact.note}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

/** Só o caminho, bem apagado: os números da série estão no cartão Evolução. */
function Backdrop({ points }: { points: ValuePoint[] }) {
  const line = sparkPoints(
    lastMonths(points, 12).map((point) => ({ close: point.market_value })),
    600,
    160,
  );
  if (line === null) return null;
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 600 160"
      preserveAspectRatio="none"
      className="text-on-panel pointer-events-none absolute inset-x-0 bottom-0 -z-10 h-3/5 w-full"
    >
      <polygon points={`2,160 ${line} 598,160`} fill="currentColor" opacity="0.05" />
      <polyline
        points={line}
        fill="none"
        stroke="currentColor"
        strokeWidth="2"
        vectorEffect="non-scaling-stroke"
        opacity="0.16"
      />
    </svg>
  );
}

/** Quatro números do mesmo tamanho: lucro, proventos, rentabilidade e dividend yield. */
export function OverviewKpis({
  summary,
  income,
  returns,
  yields,
  hidden,
  wholeReturn,
}: {
  summary: CurrencySummary;
  /** `null` enquanto carrega ou sem proventos. */
  income: { last_12_months: string; monthly_average: string; average_months: number } | null;
  returns: PortfolioReturns | null;
  yields: { dividend: string | null; onCost: string | null };
  hidden: boolean;
  /** A tela está numa moeda só, e a rentabilidade continua sendo a da carteira inteira. */
  wholeReturn: boolean;
}) {
  const { currency } = summary;
  const money = (value: string) => formatMoney(value, currency, hidden);
  const year = returns ? returnOver(returns, 12) : null;
  const total = returns?.totals.portfolio ?? null;
  const since = returns?.points[0]?.date;
  // Com menos de 12 meses de histórico, o principal é o total.
  const main = year?.pct ?? total;
  const percent = (value: string) => formatPercent(value, hidden).replace("+", "");
  const none = <span className="text-muted">sem dado</span>;
  return (
    <dl className="grid grid-cols-2 gap-4 lg:grid-cols-4 lg:gap-6">
      <Kpi
        label="Lucro na bolsa"
        value={
          summary.total_return === null ? (
            none
          ) : (
            <SignedMoney amount={summary.total_return} currency={currency} hidden={hidden} />
          )
        }
        note={
          summary.total_return === null
            ? "precisa das cotações"
            : `${summary.total_return_pct === null ? "" : `${formatPercent(summary.total_return_pct, hidden)}, `}com proventos, do que você tem hoje`
        }
      />
      <Kpi
        label="Proventos em 12 meses"
        value={income ? money(income.last_12_months) : none}
        note={
          income
            ? `${money(income.monthly_average)} por mês${income.average_months < 12 ? ` (${averageNote(income.average_months)})` : ""}`
            : "nenhum ainda"
        }
      />
      <Kpi
        label={year || !since ? "Rentabilidade em 12 meses" : "Rentabilidade total"}
        value={main === null ? none : <SignedPercent value={main} hidden={hidden} />}
        note={
          main === null
            ? "veja o motivo em Quanto a bolsa rendeu"
            : [
                year && total !== null && since
                  ? `${formatPercent(total, hidden)} desde ${formatDate(since)}`
                  : since && `desde ${formatDate(since)}`,
                year?.cdi && `CDI ${formatPercent(year.cdi, hidden)}`,
                wholeReturn && "carteira inteira, em reais",
              ]
                .filter(Boolean)
                .join(" · ")
        }
      />
      <Kpi
        label="Dividend yield"
        hint={<TermHint term="Dividend yield (DY)" />}
        value={yields.dividend === null ? none : percent(yields.dividend)}
        note={
          yields.onCost === null
            ? "proventos de 12 meses sobre o preço"
            : `${percent(yields.onCost)} sobre o que você pagou`
        }
      />
    </dl>
  );
}

function Kpi({
  label,
  hint,
  value,
  note,
}: {
  label: string;
  hint?: React.ReactNode;
  value: React.ReactNode;
  note: string;
}) {
  return (
    <div className={`${TILE} min-w-0`}>
      <dt className={`${KPI_LABEL} flex min-h-6 items-center gap-1`}>
        {label}
        {hint}
      </dt>
      <dd className={`${KPI_2} max-sm:text-xl`}>{value}</dd>
      <dd className="text-muted text-xs tabular-nums">{note}</dd>
    </div>
  );
}
