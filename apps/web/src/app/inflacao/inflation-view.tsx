"use client";

import { Skeleton } from "@/components/card";
import { LoadError } from "@/components/load-error";
import { usePortfolio } from "@/components/portfolio-provider";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";

import { BasketCard } from "./basket-card";
import { PriceGroupsCard } from "./price-groups-card";

/** A inflação de verdade: a oficial, a do gasto da pessoa e a da cesta fixa dela. */
export function InflationView() {
  const { hidden } = usePortfolio();
  const prices = useResource(api.getPrices);
  const basket = useResource(api.getBasket);
  return (
    <div className="flex flex-col gap-6">
      <h1 className="sr-only">Inflação</h1>
      {prices.state.kind === "loading" && (
        <Skeleton label="Lendo os preços no IBGE…" className="h-96" />
      )}
      {prices.state.kind === "error" && (
        <LoadError message={prices.state.message} onRetry={prices.reload} />
      )}
      {prices.state.kind === "ready" && (
        <PriceGroupsCard data={prices.state.data} hidden={hidden} />
      )}
      {basket.state.kind === "loading" && (
        <Skeleton label="Carregando a sua cesta…" className="h-64" />
      )}
      {basket.state.kind === "error" && (
        <LoadError message={basket.state.message} onRetry={basket.reload} />
      )}
      {basket.state.kind === "ready" && (
        <BasketCard data={basket.state.data} hidden={hidden} reload={basket.reload} />
      )}
    </div>
  );
}
