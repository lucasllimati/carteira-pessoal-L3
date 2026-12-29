"use client";

import { useCallback } from "react";

import { IndexChart } from "@/components/charts/index-chart";
import { LoadError } from "@/components/load-error";
import { usePortfolio } from "@/components/portfolio-provider";
import { useScopedResource } from "@/components/use-scoped-resource";
import * as api from "@/lib/api";
import {
  formatDate,
  formatMonth,
  formatPercent,
  formatShare,
  type CurrencyCode,
} from "@/lib/format";
import { behindCdi, riskStats, underwater } from "@/lib/risk";
import { CARD } from "@/components/ui";
import { count } from "@/lib/plural";
import { whenFree } from "@/lib/when-free";

const TILE = "flex flex-col gap-0.5";

function duration(days: number): string {
  if (days < 45) return count(days, "dia");
  const months = Math.round(days / 30.44);
  return months < 24
    ? `cerca de ${count(months, "mês", "meses")}`
    : `cerca de ${(months / 12).toFixed(1).replace(".", ",")} anos`;
}

/**
 * "Tamanho do susto" da bolsa (aba Risco, plano 2026-12-11, 8.3): quanto está abaixo do
 * pico agora, a maior queda com o tempo até voltar ao pico e o pior período de 12 meses.
 * Da mesma série da Rentabilidade (histórico inteiro, ponderada no tempo), então aporte
 * e venda não mexem nos números. Precisa das cotações.
 */
export function RiskCard({
  currency,
  combined = false,
}: {
  currency: CurrencyCode;
  /** "Tudo": a bolsa inteira em reais, com o dólar pela PTAX de cada dia. */
  combined?: boolean;
}) {
  const { quotes, hidden } = usePortfolio();
  const load = useCallback(
    () =>
      quotes
        ? whenFree(() => api.getReturns(currency, true, null, combined))
        : Promise.resolve(null),
    [currency, combined, quotes],
  );
  const state = useScopedResource(load, `${currency} ${combined} ${quotes}`);

  return (
    <section aria-labelledby="risco-queda" className={CARD}>
      <div>
        <h2 id="risco-queda" className="font-display text-lg font-semibold">
          Quedas da bolsa
        </h2>
        <p className="text-muted text-sm">
          O tamanho do susto que a sua bolsa já deu, pela rentabilidade ponderada no tempo: aportes
          e vendas não contam. Serve para saber quanto pode cair antes de você se assustar.
        </p>
      </div>
      {!quotes ? (
        <p className="text-muted text-sm">Ligue as cotações para ver as quedas.</p>
      ) : state.state.kind === "loading" ? (
        <div role="status" className="bg-mist h-24 animate-pulse rounded-xl">
          <span className="sr-only">Calculando as quedas…</span>
        </div>
      ) : state.state.kind === "error" ? (
        <LoadError message={state.state.message} onRetry={state.reload} />
      ) : (
        <Stats data={state.state.data} hidden={hidden} />
      )}
    </section>
  );
}

function Stats({ data, hidden }: { data: api.PortfolioReturns | null; hidden: boolean }) {
  const stats = data ? riskStats(data.points, data.months) : null;
  if (!stats) return <p className="text-muted text-sm">Ainda sem histórico para medir quedas.</p>;
  const { current, worst, worst12, shortHistory } = stats;
  const atPeak = Number(current) === 0;
  const behind = data && behindCdi(data.points);
  return (
    <>
      {shortHistory && (
        <p className="bg-mist rounded-xl px-4 py-3 text-sm">
          Ainda há menos de 12 meses de histórico: é pouco tempo para comparar quedas. Estes números
          mudam bastante até a série ter alguns anos.
        </p>
      )}
      <dl className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className={TILE}>
          <dt className="text-muted text-sm">Agora, abaixo do pico</dt>
          <dd className="text-xl font-semibold tabular-nums">
            {atPeak ? "No pico" : formatPercent(current, hidden)}
          </dd>
        </div>
        <div className={TILE}>
          <dt className="text-muted text-sm">Maior queda</dt>
          <dd className="text-xl font-semibold tabular-nums">{formatPercent(worst.pct, hidden)}</dd>
          {Number(worst.pct) < 0 && (
            <dd className="text-muted text-xs">
              de {formatDate(worst.peak)} a {formatDate(worst.trough)}
            </dd>
          )}
        </div>
        <div className={TILE}>
          <dt className="text-muted text-sm">Tempo para voltar ao pico</dt>
          <dd className="text-xl font-semibold">
            {Number(worst.pct) === 0
              ? "—"
              : worst.days === null
                ? "Ainda não voltou"
                : duration(worst.days)}
          </dd>
          {worst.recovered && (
            <dd className="text-muted text-xs">voltou em {formatDate(worst.recovered)}</dd>
          )}
        </div>
        <div className={TILE}>
          <dt className="text-muted text-sm">Pior período de 12 meses</dt>
          {worst12 === null ? (
            <dd className="text-muted text-sm">Precisa de 12 meses de histórico.</dd>
          ) : (
            <>
              <dd className="text-xl font-semibold tabular-nums">
                {formatPercent(worst12.pct, hidden)}
              </dd>
              <dd className="text-muted text-xs">
                de {formatMonth(worst12.from)} a {formatMonth(worst12.to)}
              </dd>
            </>
          )}
        </div>
      </dl>
      {behind && (
        <p className="bg-mist rounded-xl px-4 py-3 text-sm">
          {Number(behind.pct) === 0 ? (
            "Contra o CDI, a sua bolsa está no melhor momento até aqui."
          ) : (
            <>
              Contra o CDI, o melhor momento foi em {formatDate(behind.since)}. De lá para cá, ficou{" "}
              <strong>{formatShare(behind.pct.replace("-", ""), hidden)}</strong> para trás.
            </>
          )}
        </p>
      )}
      {data && !hidden && <DropChart data={data} />}
    </>
  );
}

const PCT = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 0 });

/** Quanto a bolsa da pessoa e o Ibovespa estavam abaixo do próprio pico, dia a dia. */
function DropChart({ data }: { data: api.PortfolioReturns }) {
  const market = underwater(data.points.map((p) => p.ibovespa));
  const hasMarket = market.some((value) => value !== null);
  const text = (value: number | null) =>
    value === null ? "sem dado" : formatPercent(value.toFixed(2), false);
  const mine = data.points.map((p) => Number(p.drawdown));
  return (
    <div className="flex flex-col gap-2">
      <h3 className="font-semibold">Cada queda, dia a dia</h3>
      <p className="text-muted text-sm">
        Zero é o pico.{" "}
        {hasMarket
          ? "Se a sua linha fica acima da do Ibovespa, você caiu menos que o mercado."
          : ""}
      </p>
      <IndexChart
        dates={data.points.map((p) => p.date)}
        labels={data.points.map((p) => formatMonth(p.date.slice(0, 7)))}
        titles={data.points.map((p) => formatDate(p.date))}
        baseline={0}
        formatTick={(value) => `${PCT.format(value)}%`}
        series={[
          {
            key: "portfolio",
            name: "Minha bolsa",
            color: "var(--series-1)",
            main: true,
            values: mine,
            texts: mine.map(text),
          },
          ...(hasMarket
            ? [
                {
                  key: "ibovespa",
                  name: "Ibovespa",
                  color: "var(--cat-6)",
                  values: market,
                  texts: market.map(text),
                },
              ]
            : []),
        ]}
        help={[
          "Cada linha mostra quanto faltava para voltar ao maior valor até ali.",
          "Quando encosta em zero, voltou ao pico. Vale longo é queda que demorou a passar.",
        ]}
        ariaLabel="Quanto a sua bolsa e o Ibovespa estavam abaixo do pico, dia a dia"
      />
    </div>
  );
}
