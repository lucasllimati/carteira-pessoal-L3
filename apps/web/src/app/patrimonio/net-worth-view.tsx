"use client";

import { useCallback } from "react";

import { Skeleton } from "@/components/card";
import { InvestInvite } from "@/components/finance";
import { HealthCard } from "@/components/health-card";
import { NetWorthCard, useDollarRate } from "@/components/net-worth-card";
import { NetWorthHistoryCard } from "@/components/net-worth-history-card";
import { usePortfolio } from "@/components/portfolio-provider";
import { PortfolioUnavailable } from "@/components/service-status";
import { Story } from "@/components/story";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { convertMoney, isRate, subtractMoney } from "@/lib/decimal";
import { todayIso } from "@/lib/forms";
import { averageIncome, closedMonths, realSpending } from "@/lib/insights";
import { liquidityOf } from "@/lib/liquidity";
import { currentMonth, moneyPositions } from "@/lib/finance";
import { incomeInReais } from "@/lib/in-reais";
import { netWorthStory } from "@/lib/screen-stories";
import { whenFree } from "@/lib/when-free";

import { LiquidityCard } from "./liquidity-card";
import { FgtsCard } from "./fgts-card";
import { YearAgoCard } from "./year-ago-card";

const loadHistory = () => whenFree(api.getNetWorthHistory);

/**
 * "Estou ficando mais rico?": patrimônio líquido (investimentos da carteira principal +
 * reserva + contas − faturas), taxa de poupança, metas de patrimônio e de renda passiva
 * e o mês a mês. Só a carteira principal é patrimônio real (ADR 0009).
 */
export function NetWorthView() {
  const { data, hidden, status, offline, activePortfolio, activePortfolioId } = usePortfolio();
  const reserve = useResource(api.getReserve);
  const loadFinance = useCallback(() => api.getFinanceSummary(currentMonth()), []);
  const finance = useResource(loadFinance);
  const income = useResource(api.getIncome);
  // O que cai em dólar entra na renda passiva convertido (a meta, a saúde e "os proventos cobrem").
  const incomeRead = income.state.kind === "ready" ? income.state.data : null;
  const hasDollarIncome =
    Number(incomeRead?.summary.find((s) => s.currency === "USD")?.total ?? 0) !== 0;
  const hasDollarAssets =
    Number(data?.summary.find((s) => s.currency === "USD")?.net_worth ?? 0) > 0;
  const ptax = useDollarRate(hasDollarIncome || hasDollarAssets);
  const loans = useResource(api.listLoans);
  // Um pedido só: a rota tem trava por pessoa, e o mês a mês e a meta usam a mesma série.
  const history = useResource(loadHistory);
  // A série traz 13 meses, para comparar com o mesmo mês do ano passado; o resto usa 12.
  const recent =
    history.state.kind === "ready"
      ? { ...history, state: { ...history.state, data: history.state.data.slice(-12) } }
      : history;

  const isMain = activePortfolio ? activePortfolio.is_main : activePortfolioId === null;
  if (!isMain) {
    return (
      <p className="bg-surface text-muted rounded-2xl p-5 text-sm sm:p-6">
        O patrimônio soma a carteira principal com a reserva e as contas de Finanças. Troque para a
        carteira principal no seletor do topo para vê-lo.
      </p>
    );
  }
  if (!data && offline) return <PortfolioUnavailable />;
  const waiting =
    (!data && status.kind === "loading") ||
    reserve.state.kind === "loading" ||
    finance.state.kind === "loading" ||
    income.state.kind === "loading" ||
    loans.state.kind === "loading" ||
    ptax.state.kind === "loading";
  if (waiting) {
    return (
      <div className="flex flex-col gap-6">
        <Skeleton label="Carregando o patrimônio" className="h-72" />
        <Skeleton label="Carregando o mês a mês" className="h-64" />
      </div>
    );
  }
  const brl = data?.summary.find((s) => s.currency === "BRL");
  const reserves = reserve.state.kind === "ready" ? reserve.state.data : [];
  const usd = data?.summary.find((s) => s.currency === "USD");
  const reserveOf = (currency: api.ReserveOverview["currency"]) =>
    reserves.find((o) => o.currency === currency);
  const quoted = ptax.state.kind === "ready" ? ptax.state.data.rate : null;
  const incomeData =
    incomeRead && hasDollarIncome && quoted && isRate(quoted)
      ? incomeInReais(incomeRead, quoted)
      : incomeRead;
  const financeData = finance.state.kind === "ready" ? finance.state.data : null;
  const hasDollars =
    Number(usd?.net_worth ?? 0) !== 0 ||
    Number(reserveOf("USD")?.current_value ?? 0) !== 0 ||
    (financeData?.accounts.some((a) => a.currency === "USD" && Number(a.balance) !== 0) ?? false);

  const dollars = subtractMoney(usd?.net_worth ?? "0.00", usd?.holdings_value ?? "0.00");
  const abroad = quoted && isRate(quoted) ? convertMoney(dollars, quoted) : "0.00";
  const cash = moneyPositions(financeData?.accounts ?? []).find((p) => p.currency === "BRL");
  const liquidity = liquidityOf({
    cash: cash?.cash ?? "0.00",
    cards: cash?.cards ?? "0.00",
    reserve: reserveOf("BRL") ?? null,
    holdings: data?.holdings ?? [],
    stocks: subtractMoney(brl?.net_worth ?? "0.00", brl?.holdings_value ?? "0.00"),
    abroad,
    today: todayIso(),
  });

  return (
    <div className="flex flex-col gap-6">
      <h1 className="sr-only">Patrimônio</h1>
      {recent.state.kind === "ready" && <Story text={netWorthStory(recent.state.data, hidden)} />}
      <NetWorthCard
        investments={brl?.net_worth ?? "0.00"}
        reserve={{
          data: reserveOf("BRL") ?? null,
          failed: reserve.state.kind === "error",
        }}
        finance={{
          data: financeData,
          failed: finance.state.kind === "error",
        }}
        income={{
          data: incomeData?.summary.find((s) => s.currency === "BRL") ?? null,
          failed: income.state.kind === "error",
        }}
        withoutDollars={hasDollarIncome && incomeData === incomeRead}
        foreignInvestments={usd?.net_worth}
        foreignReserve={reserveOf("USD")?.current_value}
        onRetry={() => {
          void Promise.all([reserve.reload(), finance.reload(), income.reload()]);
        }}
        incomeMonths={incomeData?.months.filter((m) => m.currency === "BRL") ?? null}
        netWorthHistory={recent.state.kind === "ready" ? recent.state.data : null}
        hidden={hidden}
      />
      {history.state.kind === "ready" && (
        <YearAgoCard
          month={currentMonth()}
          history={history.state.data}
          income={incomeData?.months ?? []}
          closed={financeData?.closed ?? []}
          hidden={hidden}
        />
      )}
      <HealthCard
        input={{
          finance: financeData,
          // Sem reserva cadastrada é zero mês; sem carregar, fica fora da nota.
          reserve:
            reserve.state.kind === "ready"
              ? (reserveOf("BRL") ?? { current_value: "0.00", locked_value: "0.00" })
              : null,
          loans: loans.state.kind === "ready" ? loans.state.data : null,
          monthlyIncome:
            incomeData?.summary.find((s) => s.currency === "BRL")?.monthly_average ?? null,
          positions: data?.positions.filter((p) => p.currency === "BRL") ?? [],
        }}
        hidden={hidden}
      />
      <LiquidityCard
        money={liquidity}
        flow={{
          income: averageIncome(closedMonths(financeData?.closed ?? [], "BRL", currentMonth())),
          expense: realSpending(financeData),
        }}
        incomplete={reserve.state.kind === "error" || finance.state.kind === "error"}
        withoutDollars={Number(dollars) > 0 && abroad === "0.00"}
        hidden={hidden}
      />
      <NetWorthHistoryCard
        hidden={hidden}
        summary={brl}
        reserve={reserveOf("BRL")?.current_value}
        hasDollars={hasDollars}
        history={recent}
      />
      <FgtsCard hidden={hidden} />
      {/* Quem ainda não investe (só usa Finanças) vê o convite curto aqui. */}
      {!brl && <InvestInvite />}
    </div>
  );
}
