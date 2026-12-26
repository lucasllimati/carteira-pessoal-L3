"use client";

import Link from "next/link";
import { useCallback } from "react";

import * as api from "@/lib/api";
import type { CurrencyCode } from "@/lib/format";
import { milestones } from "@/lib/magic";
import { whenFree } from "@/lib/when-free";

import { usePortfolio } from "./portfolio-provider";
import { useResource } from "./use-resource";

const SHOWN = 4;

const names = (tickers: string[]) =>
  tickers.length <= SHOWN
    ? tickers.join(", ")
    : `${tickers.slice(0, SHOWN).join(", ")} e mais ${tickers.length - SHOWN}`;

/**
 * Aviso da Visão geral quando um ativo alcança a meta ou o número mágico (média do ano).
 * É um extra: enquanto carrega, se falhar ou sem nada alcançado, não ocupa espaço.
 */
export function GoalMilestones({ currency }: { currency: CurrencyCode | null }) {
  const { quotes } = usePortfolio();
  const load = useCallback(() => whenFree(() => api.getMagicNumber(quotes)), [quotes]);
  const { state } = useResource(load);
  if (state.kind !== "ready") return null;
  const reached = milestones(
    state.data.assets.filter((a) => currency === null || a.currency === currency),
    "year_average",
  );
  if (reached.goalsDone.length === 0 && reached.magicReached.length === 0) return null;

  return (
    <section
      aria-label="Metas alcançadas"
      className="bg-surface flex flex-wrap items-center justify-between gap-3 rounded-2xl p-4 text-sm sm:px-6"
    >
      <ul className="flex flex-col gap-1">
        {reached.goalsDone.length > 0 && (
          <li>
            <span aria-hidden="true" className="text-gain font-semibold">
              ✓{" "}
            </span>
            <strong>Meta alcançada:</strong> {names(reached.goalsDone)}
          </li>
        )}
        {reached.magicReached.length > 0 && (
          <li>
            <span aria-hidden="true" className="text-gain font-semibold">
              ✓{" "}
            </span>
            <strong>No número mágico:</strong> {names(reached.magicReached)}
          </li>
        )}
      </ul>
      <Link href="/metas" className="text-brand font-semibold underline-offset-4 hover:underline">
        Ver metas
      </Link>
    </section>
  );
}
