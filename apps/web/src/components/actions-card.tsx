"use client";

import { useState } from "react";

import type { Alert } from "@/lib/alerts";
import { buyRecommendations, type ClassGap, homeOpportunities } from "@/lib/analysis";
import type { Position, WatchItem } from "@/lib/api";
import type { Limits } from "@/lib/concentration";
import type { CurrencyCode } from "@/lib/format";

import { Card, CardHeader } from "./card";
import { AlertsCard, TopOpportunitiesCard, TopRecommendationsCard } from "./dashboard-cards";
import { Segmented } from "./segmented";

type Tab = "todo" | "buy" | "opportunities";

/**
 * "O que fazer agora" (T1): pendências, o que comprar para rebalancear e oportunidades num
 * cartão só. Abre na primeira aba que tem algo a dizer; a escolha da pessoa vale depois.
 */
export function ActionsCard({
  alerts,
  positions,
  classes,
  watch,
  currency,
  hidden,
  quotes,
  limits,
}: {
  alerts: Alert[];
  positions: Position[];
  classes: readonly ClassGap[];
  watch: WatchItem[];
  /** `null` = as duas moedas; cada linha mostra a sua. */
  currency: CurrencyCode | null;
  hidden: boolean;
  quotes: boolean;
  limits: Limits;
}) {
  const [chosen, setChosen] = useState<Tab | null>(null);
  const buy = buyRecommendations(positions, classes, limits).length;
  const opportunities = quotes
    ? homeOpportunities(
        positions,
        watch.filter((w) => currency === null || w.currency === currency),
        limits,
      ).length
    : 0;
  const first: Tab =
    alerts.length > 0 ? "todo" : buy > 0 ? "buy" : opportunities > 0 ? "opportunities" : "todo";
  const tab = chosen ?? first;
  return (
    <Card labelledBy="o-que-fazer">
      <CardHeader id="o-que-fazer" title="O que fazer agora" />
      <Segmented
        label="O que ver"
        value={tab}
        onChange={setChosen}
        options={[
          { value: "todo", label: "A fazer", count: alerts.length },
          { value: "buy", label: "Comprar" },
          { value: "opportunities", label: "Oportunidades" },
        ]}
      />
      {tab === "todo" && <AlertsCard alerts={alerts} embedded />}
      {tab === "buy" && (
        <TopRecommendationsCard
          positions={positions}
          classes={classes}
          hidden={hidden}
          limits={limits}
          embedded
        />
      )}
      {tab === "opportunities" && (
        <TopOpportunitiesCard
          positions={positions}
          watch={watch}
          currency={currency}
          hidden={hidden}
          quotes={quotes}
          limits={limits}
          embedded
        />
      )}
    </Card>
  );
}
