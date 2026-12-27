"use client";

import { useCallback } from "react";

import { AssetLink } from "@/components/asset-link";
import { Pulse } from "@/components/card";
import { LoadError } from "@/components/load-error";
import { CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import type { Position } from "@/lib/api";
import { BOOK_DROP_PCT, type FundAlert, fundAlerts, VACANCY_POINTS } from "@/lib/fund-alerts";
import { fundTickers } from "@/lib/fund-report";
import { count } from "@/lib/plural";

/** O que cabe num pedido do histórico (limite da API). */
const MAX_FUNDS = 60;

/**
 * Avisos dos FIIs da pessoa. Dados públicos da CVM e os proventos dela: nenhum código sai do
 * computador da API. `quiet` (Resumo da semana): só aparece quando há aviso.
 */
export function FundAlertsCard({ funds, quiet = false }: { funds: Position[]; quiet?: boolean }) {
  const asked = fundTickers(funds).slice(0, MAX_FUNDS).join(",");
  const load = useCallback(async () => {
    const tickers = asked.split(",").filter(Boolean);
    if (tickers.length === 0) return [];
    const [reports, averages, cuts] = await Promise.all([
      api.getFundReports(tickers),
      api.getFundAverages(tickers, false),
      api.getIncomeCuts(),
    ]);
    return fundAlerts(tickers, reports, averages.items, cuts.items);
  }, [asked]);
  const { state, reload } = useResource(load);
  if (quiet && (state.kind !== "ready" || state.data.length === 0)) return null;
  return (
    <section aria-labelledby="avisos-fundos" className={`${CARD} min-w-0`}>
      <div>
        <h2 id="avisos-fundos" className={CARD_TITLE}>
          Avisos dos fundos
        </h2>
        <p className={SUBTITLE}>O que mudou e merece um olhar no relatório do fundo.</p>
      </div>
      {state.kind === "loading" ? (
        <Pulse
          label="Procurando mudanças nos fundos…"
          className="bg-mist h-64 rounded-xl sm:h-16"
        />
      ) : state.kind === "error" ? (
        <LoadError message={state.message} onRetry={reload} />
      ) : (
        <FundAlertList alerts={state.data} />
      )}
    </section>
  );
}

export function FundAlertList({ alerts }: { alerts: FundAlert[] }) {
  return (
    <>
      {alerts.length === 0 ? (
        <p className="text-sm">Nenhum aviso nos seus fundos agora.</p>
      ) : (
        <ul
          aria-label={count(alerts.length, "aviso", "avisos")}
          className="divide-line -my-1 divide-y text-sm"
        >
          {alerts.map((alert) => (
            <li
              key={`${alert.ticker}-${alert.kind}`}
              className="grid gap-x-4 gap-y-0.5 py-3 sm:grid-cols-[6rem_10rem_1fr]"
            >
              <span className="font-semibold">
                <AssetLink ticker={alert.ticker} />
              </span>
              <span className="font-medium">{alert.title}</span>
              <span className="text-muted">{alert.detail}</span>
            </li>
          ))}
        </ul>
      )}
      <p className="text-muted max-w-prose text-xs">
        Avisamos com rendimento mais de 10% abaixo do de costume, {VACANCY_POINTS} pontos a mais de
        vacância num trimestre, patrimônio {BOOK_DROP_PCT}% menor em 12 meses ou informe atrasado.
        Não é recomendação de compra ou venda.
      </p>
    </>
  );
}
