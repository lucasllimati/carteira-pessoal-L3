"use client";

import { useCallback } from "react";

import { SignedMoney } from "@/components/finance";
import { LoadError } from "@/components/load-error";
import { usePortfolio } from "@/components/portfolio-provider";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { formatMoney, formatPercent } from "@/lib/format";
import { whenFree } from "@/lib/when-free";
import { TILE } from "@/components/ui";

const loadNetWorth = () => whenFree(api.getNetWorthHistory);

/**
 * Como o mês rendeu e onde ele terminou: a rentabilidade da bolsa no mês (ponderada no
 * tempo, com o CDI do mesmo mês) e o ganho em reais, que só saem com as cotações ligadas,
 * e o patrimônio no fim do mês (o mesmo do mês a mês do Patrimônio: investimentos pelo
 * custo, contas e cartões). Tudo em reais; quem tem dólar vê a bolsa inteira, com o dólar
 * pela PTAX de cada dia, como na Visão geral.
 */
export function MonthPerformance({
  month,
  hidden,
  partial,
}: {
  month: string;
  hidden: boolean;
  partial: boolean;
}) {
  const { quotes, data } = usePortfolio();
  const anyDollars = data?.summary.some((s) => s.currency === "USD") ?? false;
  const loadReturns = useCallback(
    () =>
      quotes
        ? whenFree(() => api.getReturns("BRL", true, null, anyDollars))
        : Promise.resolve(null),
    [quotes, anyDollars],
  );
  const returns = useResource(loadReturns);
  const netWorth = useResource(loadNetWorth);

  const row =
    returns.state.kind === "ready" && returns.state.data
      ? (returns.state.data.months.find((m) => m.month === month) ?? null)
      : null;
  // Sem a PTAX de algum dia, a API não devolve a série: não é falta de bolsa no mês.
  const noDollarRate = returns.state.kind === "ready" && returns.state.data?.fx_missing === true;
  const point =
    netWorth.state.kind === "ready"
      ? (netWorth.state.data.find((p) => p.month === month) ?? null)
      : null;

  return (
    <div className="flex flex-col gap-2">
      <dl className="grid gap-3 sm:grid-cols-3">
        <div className={TILE}>
          <dt className="text-muted text-sm">Rentabilidade da bolsa no mês</dt>
          {!quotes ? (
            <dd className="text-muted text-sm">Ligue as cotações para ver.</dd>
          ) : returns.state.kind === "loading" ? (
            <dd className="bg-mist h-7 w-24 animate-pulse rounded">
              <span className="sr-only">Carregando…</span>
            </dd>
          ) : returns.state.kind === "error" ? (
            <dd>
              <LoadError message={returns.state.message} onRetry={returns.reload} />
            </dd>
          ) : row === null ? (
            <dd className="text-muted text-sm">
              {noDollarRate ? "Sem a cotação do dólar agora." : "Sem bolsa neste mês."}
            </dd>
          ) : (
            <>
              <dd className="text-xl font-semibold tabular-nums">
                {formatPercent(row.portfolio, hidden)}
              </dd>
              {row.cdi !== null && (
                <dd className="text-muted text-xs">CDI {formatPercent(row.cdi, hidden)}</dd>
              )}
            </>
          )}
        </div>
        <div className={TILE}>
          <dt className="text-muted text-sm">Ganho da bolsa no mês</dt>
          {row === null ? (
            <dd className="text-muted text-sm">—</dd>
          ) : (
            <>
              <dd className="text-xl">
                <SignedMoney
                  amount={row.gain}
                  currency="BRL"
                  hidden={hidden}
                  gainLabel="ganho"
                  lossLabel="perda"
                />
              </dd>
              <dd className="text-muted text-xs">
                valorização, vendas e proventos, sem o dinheiro novo
                {anyDollars ? "; dólar em reais" : ""}
              </dd>
            </>
          )}
        </div>
        <div className={TILE}>
          <dt className="text-muted text-sm">
            {partial ? "Patrimônio até hoje, pelo custo" : "Patrimônio no fim do mês, pelo custo"}
          </dt>
          {netWorth.state.kind === "loading" ? (
            <dd className="bg-mist h-7 w-28 animate-pulse rounded">
              <span className="sr-only">Carregando…</span>
            </dd>
          ) : netWorth.state.kind === "error" ? (
            <dd>
              <LoadError message={netWorth.state.message} onRetry={netWorth.reload} />
            </dd>
          ) : point === null ? (
            <dd className="text-muted text-sm">—</dd>
          ) : (
            <>
              <dd className="text-xl font-semibold tabular-nums">
                {formatMoney(point.total, "BRL", hidden)}
              </dd>
              <dd className="text-muted text-xs">
                investimentos pelo custo, contas e cartões, como no mês a mês do Patrimônio
              </dd>
            </>
          )}
        </div>
      </dl>
    </div>
  );
}
