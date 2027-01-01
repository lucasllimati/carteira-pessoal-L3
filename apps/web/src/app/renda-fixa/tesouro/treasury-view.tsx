"use client";

import { useCallback } from "react";

import { Skeleton } from "@/components/card";
import { LoadError } from "@/components/load-error";
import { usePortfolio } from "@/components/portfolio-provider";
import { QuotesInvite } from "@/components/quotes-invite";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";

import { RatesCard } from "./rates-card";

/** As taxas do Tesouro Direto de hoje, e como elas andaram. */
export function TreasuryView() {
  const { quotes } = usePortfolio();
  const rates = useResource(useCallback(() => api.getTreasuryRates(quotes), [quotes]));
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
        <RatesCard data={rates.state.data} />
      )}
    </div>
  );
}
