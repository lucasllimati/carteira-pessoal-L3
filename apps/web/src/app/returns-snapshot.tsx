"use client";

import Link from "next/link";
import { useCallback, useState } from "react";

import { usePortfolio } from "@/components/portfolio-provider";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { todayIso } from "@/lib/forms";
import { formatDate, formatPercent } from "@/lib/format";
import { periodStart } from "@/lib/returns";

const BUTTON =
  "border-line hover:bg-mist focus-visible:outline-brand inline-flex min-h-11 items-center rounded-full border px-4 text-sm font-semibold focus-visible:outline-2 disabled:opacity-60";
const LINK =
  "text-brand inline-flex min-h-11 items-center text-sm font-medium underline-offset-4 hover:underline";

/**
 * Faixa do topo da Visão geral: quanto a bolsa rendeu em 12 meses ao lado do CDI (a mesma
 * conta da Rentabilidade, ponderada no tempo; carteira com menos de um ano: desde o
 * início), o botão de cotações e o atalho para a Rentabilidade. Sem cotações, só o
 * convite para ligá-las (a conta precisa delas).
 */
export function ReturnsSnapshot({ hasDollars }: { hasDollars: boolean }) {
  const { quotes, setQuotes, refresh, status, hidden } = usePortfolio();
  const [refreshing, setRefreshing] = useState(false);
  const busy = refreshing || status.kind === "loading";

  return (
    <div className="bg-surface flex flex-wrap items-center justify-between gap-x-4 gap-y-2 rounded-2xl px-5 py-3">
      <p className="text-sm">
        {quotes ? (
          <Twelve hasDollars={hasDollars} hidden={hidden} />
        ) : (
          <span className="text-muted">
            Ligue as cotações para ver quanto a bolsa rendeu ao lado do CDI.
          </span>
        )}
      </p>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
        <button
          type="button"
          disabled={busy}
          onClick={() => {
            if (!quotes) {
              setQuotes(true);
              return;
            }
            setRefreshing(true);
            void refresh().finally(() => setRefreshing(false));
          }}
          className={BUTTON}
        >
          {!quotes ? "Ligar cotações" : busy ? "Atualizando…" : "Atualizar cotações"}
        </button>
        <Link href="/analise#rentabilidade" className={LINK}>
          Ver quanto cresceu
        </Link>
      </div>
    </div>
  );
}

function Twelve({ hasDollars, hidden }: { hasDollars: boolean; hidden: boolean }) {
  const since = periodStart("12m", todayIso());
  const load = useCallback(
    () => api.getReturns("BRL", true, since, hasDollars),
    [since, hasDollars],
  );
  const { state } = useResource(load);
  if (state.kind === "loading") {
    return <span className="text-muted">Calculando quanto rendeu…</span>;
  }
  const data = state.kind === "ready" ? state.data : null;
  const portfolio = data?.totals.portfolio ?? null;
  if (!data || portfolio === null || data.points.length === 0) {
    return <span className="text-muted">Ainda sem rentabilidade para mostrar.</span>;
  }
  const start = data.points[0].date;
  const span = since !== null && start <= since ? "em 12 meses" : `desde ${formatDate(start)}`;
  const cdi = data.totals.cdi ?? null;
  return (
    <>
      Na bolsa, rendeu <strong>{formatPercent(portfolio, hidden)}</strong> {span}
      {cdi !== null && (
        <>
          ; o CDI rendeu <strong>{formatPercent(cdi, hidden)}</strong>
        </>
      )}
      .
    </>
  );
}
