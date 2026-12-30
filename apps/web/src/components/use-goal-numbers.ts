"use client";

import { useCallback } from "react";

import * as api from "@/lib/api";
import type { Objective } from "@/lib/api";
import { isRate } from "@/lib/decimal";
import { currentMonth, moneyPositions } from "@/lib/finance";
import {
  followAsset,
  type Followed,
  followFixedIncome,
  followSpending,
  needs,
} from "@/lib/goal-pace";
import { incomeInReais } from "@/lib/in-reais";
import { addConverted, hasAmounts, netWorth } from "@/lib/insights";
import { whenFree } from "@/lib/when-free";

import { usePortfolio } from "./portfolio-provider";
import { useResource } from "./use-resource";

/** O mesmo dia do ano passado; 29 de fevereiro vira 28. */
function yearAgo(today: Date): string {
  const day = `${today.getFullYear() - 1}-${String(today.getMonth() + 1).padStart(2, "0")}-${String(today.getDate()).padStart(2, "0")}`;
  return day.endsWith("02-29") ? day.replace("-29", "-28") : day;
}

/** Patrimônio e renda passiva de agora: a mesma conta da tela Patrimônio. */
async function loadGoals() {
  const [reserve, finance, income, ptax, history] = await Promise.all([
    api.getReserve(),
    api.getFinanceSummary(currentMonth()),
    api.getIncome(),
    api.getPtax().catch(() => ({ rate: null, date: null })),
    whenFree(api.getNetWorthHistory),
  ]);
  return {
    reserve,
    finance,
    income,
    history,
    rate: ptax.rate && isRate(ptax.rate) ? ptax.rate : null,
  };
}

/** Os números que as metas seguem e o ritmo deles; só busca o que alguma meta usa. */
export function useGoalNumbers(objectives: Objective[]) {
  const { data, quotes, activePortfolio, activePortfolioId } = usePortfolio();
  const asked = needs(objectives);
  const base = useResource(loadGoals);
  const currencies = [
    ...new Set(
      objectives
        .filter((o) => o.follows === "asset")
        .flatMap((o) => data?.positions.find((p) => p.ticker === o.ticker)?.currency ?? []),
    ),
  ].join(",");
  const old = useResource(
    useCallback(async () => {
      const found: api.Snapshot[] = [];
      for (const currency of currencies ? currencies.split(",") : []) {
        found.push(
          await whenFree(() =>
            api.getSnapshot(currency as api.Snapshot["currency"], yearAgo(new Date()), quotes),
          ),
        );
      }
      return found;
    }, [currencies, quotes]),
  );
  const wantsSpending = asked.spending;
  const spending = useResource(
    useCallback(
      () => (wantsSpending ? api.getSpendingHistory(currentMonth()) : Promise.resolve(null)),
      [wantsSpending],
    ),
  );
  const ready = base.state.kind === "ready" ? base.state.data : null;
  const rate = ready?.rate ?? null;
  const month = currentMonth();

  function followed(objective: Objective): Followed | null {
    if (objective.follows === "asset" && data && objective.ticker)
      return followAsset(
        objective.ticker,
        data.positions,
        old.state.kind === "ready" ? old.state.data : [],
        rate,
      );
    if (objective.follows === "fixed_income" && ready)
      return followFixedIncome(ready.history, month);
    if (objective.follows === "spending" && spending.state.kind === "ready" && spending.state.data)
      return followSpending(objective.category_id, spending.state.data, month);
    return null;
  }

  const states = [base, old, spending];
  // Só a carteira principal é patrimônio (ADR 0009).
  const isMain = activePortfolio ? activePortfolio.is_main : activePortfolioId === null;
  return {
    followed,
    loading: states.some((s) => s.state.kind === "loading"),
    failed: states.some((s) => s.state.kind === "error"),
    reload: async () => {
      await Promise.all(states.filter((s) => s.state.kind === "error").map((s) => s.reload()));
    },
    goals: ready && data && isMain ? goalsNow(data, ready) : null,
  };
}

function goalsNow(data: api.Portfolio, loaded: Awaited<ReturnType<typeof loadGoals>>) {
  const { reserve, finance, income, history, rate } = loaded;
  const parts = (currency: "BRL" | "USD") => {
    const money = moneyPositions(finance.accounts).find((p) => p.currency === currency);
    return {
      investments: data.summary.find((s) => s.currency === currency)?.net_worth ?? "0.00",
      reserve: reserve.find((r) => r.currency === currency)?.current_value ?? "0.00",
      cash: money?.cash ?? "0.00",
      cards: money?.cards ?? "0.00",
    };
  };
  const usd = parts("USD");
  const dollars = income.summary.some((s) => s.currency === "USD" && Number(s.total) !== 0);
  const paid = dollars && rate ? incomeInReais(income, rate) : income;
  return {
    current: {
      net_worth: netWorth(
        hasAmounts(usd) && rate ? addConverted(parts("BRL"), usd, rate) : parts("BRL"),
      ).total,
      passive_income: paid.summary.find((s) => s.currency === "BRL")?.monthly_average ?? "0.00",
    },
    history: history.slice(-12),
    incomeMonths: paid.months.filter((m) => m.currency === "BRL"),
    withoutDollars: dollars && !rate,
  };
}
