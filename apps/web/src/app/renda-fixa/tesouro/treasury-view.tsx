"use client";

import { useCallback, useEffect, useRef } from "react";

import { Skeleton } from "@/components/card";
import { LoadError } from "@/components/load-error";
import { usePortfolio } from "@/components/portfolio-provider";
import { QuotesInvite } from "@/components/quotes-invite";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";

import { RatesCard } from "./rates-card";

/** O servidor baixa o arquivo uma vez; quem chega no meio recebe vazio e pergunta de novo. */
const RETRY_MS = 5_000;
const RETRIES = 4;

/** As taxas do Tesouro Direto de hoje, e como elas andaram. */
export function TreasuryView() {
  const { quotes } = usePortfolio();
  const rates = useResource(useCallback(() => api.getTreasuryRates(quotes), [quotes]));
  const { state, reload } = rates;
  const tries = useRef(0);
  useEffect(() => {
    if (!quotes || state.kind !== "ready" || state.data.on_date || tries.current >= RETRIES) return;
    const timer = setTimeout(() => {
      tries.current += 1;
      void reload();
    }, RETRY_MS);
    return () => clearTimeout(timer);
  }, [quotes, state, reload]);
  return (
    <div className="flex flex-col gap-6">
      <h1 className="sr-only">Taxas do Tesouro</h1>
      {!quotes ? (
        <QuotesInvite tone="warn" reason="Ligue as cotações para ver as taxas do Tesouro." />
      ) : rates.state.kind === "loading" ? (
        <Skeleton label="Lendo as taxas no Tesouro…" className="h-96" />
      ) : rates.state.kind === "error" ? (
        <LoadError message={rates.state.message} onRetry={rates.reload} />
      ) : (
        <RatesCard data={rates.state.data} onRetry={rates.reload} />
      )}
    </div>
  );
}
