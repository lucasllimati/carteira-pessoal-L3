"use client";

import { TermHint } from "@/components/term-hint";
import type { GlossaryTerm } from "@/lib/glossary";
import { GoalsCard } from "@/components/goals-card";
import Link from "next/link";
import { useCallback } from "react";

import { useResource } from "@/components/use-resource";

import * as api from "@/lib/api";
import { isRate, percentOf, sumMoney } from "@/lib/decimal";
import { moneyPositions } from "@/lib/finance";
import { formatDate, formatMoney, formatPrice } from "@/lib/format";
import { count } from "@/lib/plural";
import {
  activeMonths,
  addConverted,
  closedMonths,
  formatRate,
  hasAmounts,
  incomeCoverage,
  monthsLabel,
  netWorth,
  realSpending,
  reserveMonths,
  liquidReserve,
  savingsRate,
} from "@/lib/insights";
import { CARD } from "./ui";

// Partes do todo em ordem fixa (skill dataviz: a cor segue a parte, não a posição).
const PART_COLOR: Record<string, string> = {
  investments: "var(--cat-1)",
  reserve: "var(--cat-2)",
  cash: "var(--cat-3)",
  cards: "var(--cat-4)",
};

/** Um dado da Visão geral: carregado (ou vazio) ou com erro ao carregar. */
export type Part<T> = { data: T | null; failed: boolean };

const NO_RATE = { rate: null, date: null };

/** A cotação só é pedida quando há dólar para converter. */
export function useDollarRate(needed: boolean) {
  const load = useCallback(() => (needed ? api.getPtax() : Promise.resolve(NO_RATE)), [needed]);
  return useResource(load);
}

/**
 * Patrimônio líquido da pessoa em reais (plano 2026-11-30, fase 1): investimentos da
 * carteira principal (sem a reserva) + reserva + contas de Finanças + cartões (o que
 * devem desconta), com a composição numa barra de partes do todo e três medidas do dia a
 * dia: taxa de poupança, reserva em meses de gasto e quanto dos gastos os proventos
 * cobrem. Uma parte que não carregou é avisada (o total ficaria menor sem dizer). O que
 * está em dólar entra convertido pela PTAX de venda mais recente (ADR 0016); sem ela,
 * fica fora e a tela avisa. Oculto, some a barra.
 */
export function NetWorthCard({
  investments,
  reserve,
  finance,
  income,
  withoutDollars = false,
  foreignInvestments = "0.00",
  foreignReserve = "0.00",
  onRetry,
  netWorthHistory = null,
  incomeMonths = null,
  hidden,
}: {
  /** `net_worth` em reais da carteira principal. */
  investments: string;
  reserve: Part<api.ReserveOverview>;
  finance: Part<api.FinanceSummary>;
  /** Em reais, já com o que cai em dólar convertido. */
  income: Part<api.IncomeSummary>;
  /** Há proventos em dólar e a cotação não veio: ficaram fora de `income`. */
  withoutDollars?: boolean;
  /** Investimentos e reserva em dólar; contas e cartões saem de `finance`. */
  foreignInvestments?: string;
  foreignReserve?: string;
  onRetry: () => void;
  /** Mês a mês do patrimônio, para a meta dizer quando chega no ritmo atual. */
  netWorthHistory?: api.NetWorthPoint[] | null;
  /** Proventos por mês, em reais, para a data da meta de renda passiva. */
  incomeMonths?: api.IncomeOverview["months"] | null;
  hidden: boolean;
}) {
  const position = finance.data
    ? moneyPositions(finance.data.accounts).find((p) => p.currency === "BRL")
    : undefined;
  const dollar = finance.data
    ? moneyPositions(finance.data.accounts).find((p) => p.currency === "USD")
    : undefined;
  const brl = {
    investments,
    reserve: reserve.data?.current_value ?? "0.00",
    cash: position?.cash ?? "0.00",
    cards: position?.cards ?? "0.00",
  };
  const usd = {
    investments: foreignInvestments,
    reserve: foreignReserve,
    cash: dollar?.cash ?? "0.00",
    cards: dollar?.cards ?? "0.00",
  };
  const hasForeign = hasAmounts(usd);
  const ptax = useDollarRate(hasForeign);
  const quote =
    hasForeign &&
    ptax.state.kind === "ready" &&
    ptax.state.data.rate &&
    isRate(ptax.state.data.rate) &&
    ptax.state.data.date
      ? { rate: ptax.state.data.rate, date: ptax.state.data.date }
      : null;
  const result = netWorth(quote ? addConverted(brl, usd, quote.rate) : brl);
  const assets = sumMoney(result.parts.map((p) => p.amount));
  const flows = finance.data ? closedMonths(finance.data.closed, "BRL", finance.data.month) : [];
  const months = activeMonths(flows);
  const average = realSpending(finance.data ?? null);
  const rate = savingsRate(flows);
  const covered = reserve.data ? reserveMonths(liquidReserve(reserve.data), average) : null;
  const coverage = income.data ? incomeCoverage(income.data.monthly_average, average) : null;
  const failed = [
    reserve.failed ? "a reserva" : null,
    finance.failed ? "Finanças" : null,
    income.failed ? "os proventos" : null,
  ].filter((name): name is string => name !== null);
  const financeHint = finance.failed ? "Finanças não carregou." : null;

  return (
    <>
      <section aria-labelledby="patrimonio-liquido" className={CARD}>
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex items-center gap-1.5">
              <h2 id="patrimonio-liquido" className="font-display text-lg font-semibold">
                Patrimônio líquido
              </h2>
              <TermHint term="Patrimônio líquido" className="text-muted" />
            </div>
            <p className="text-muted text-sm">
              Investimentos da carteira principal + reserva + contas − faturas de cartão, em reais.
            </p>
          </div>
          <p className="font-display text-3xl font-semibold tabular-nums">
            {formatMoney(result.total, "BRL", hidden)}
          </p>
        </div>

        {failed.length > 0 && (
          <p role="alert" className="bg-mist rounded-xl p-3 text-sm">
            Não deu para carregar {failed.join(" e ")}: o total acima está sem essa parte.{" "}
            <button
              type="button"
              onClick={onRetry}
              className="text-brand font-medium hover:underline"
            >
              Tentar de novo
            </button>
          </p>
        )}

        {!hidden && result.parts.length > 1 && (
          <div
            aria-hidden="true"
            className="bg-mist flex h-3 w-full gap-[2px] overflow-hidden rounded-full"
          >
            {result.parts.map((part) => (
              <span
                key={part.key}
                className="h-full first:rounded-l-full last:rounded-r-full"
                style={{
                  width: `${percentOf(part.amount, assets) ?? "0"}%`,
                  background: PART_COLOR[part.key],
                }}
              />
            ))}
          </div>
        )}

        <ul className="grid grid-cols-2 gap-x-6 gap-y-3 text-sm sm:grid-cols-[repeat(auto-fit,minmax(9rem,1fr))]">
          {result.parts.map((part) => {
            const share = percentOf(part.amount, assets);
            return (
              // Rótulo em cima e valor embaixo: lado a lado, os dois se sobrepunham em 4 colunas.
              <li key={part.key} className="flex min-w-0 flex-col gap-0.5">
                <span className="text-muted flex items-center gap-2">
                  <span
                    aria-hidden="true"
                    className="size-2.5 shrink-0 rounded-sm"
                    style={{ background: PART_COLOR[part.key] }}
                  />
                  {part.label}
                  {share && !hidden && result.parts.length > 1
                    ? ` · ${formatRate(share, false)}`
                    : ""}
                </span>
                <span className="font-medium tabular-nums">
                  {formatMoney(part.amount, "BRL", hidden)}
                </span>
              </li>
            );
          })}
          {result.debts.map((debt) => (
            <li key={debt.key} className="flex min-w-0 flex-col gap-0.5">
              <span className="text-muted flex items-center gap-2">
                <span aria-hidden="true" className="w-2.5 text-center">
                  −
                </span>
                {debt.label}
              </span>
              <span className="font-medium tabular-nums">
                {formatMoney(debt.amount, "BRL", hidden)}
              </span>
            </li>
          ))}
        </ul>

        {hasForeign && (
          <p role="status" className="text-muted text-sm">
            {quote
              ? `Inclui o que está em dólar, convertido pela PTAX de venda de ${formatDate(quote.date)} (${formatPrice(quote.rate, "BRL")} por dólar). Serve para acompanhar, não para o imposto.`
              : ptax.state.kind === "loading"
                ? "Buscando a cotação do dólar no Banco Central…"
                : "Sem a cotação do dólar agora: o que está em dólar fica fora desta soma."}
          </p>
        )}

        <dl className="border-line grid gap-4 border-t pt-4 sm:grid-cols-3">
          <Measure
            label="Taxa de poupança"
            term="Taxa de poupança"
            value={rate === null ? null : formatRate(rate, hidden)}
            hint={
              financeHint ??
              (rate === null
                ? "Importe ou lance receitas em Finanças para medir."
                : `do que entrou sobrou, em ${months} ${months === 1 ? "mês fechado" : "meses fechados"} com movimento`)
            }
          />
          <Measure
            label="Reserva cobre"
            value={covered === null ? null : hidden ? "•••••" : monthsLabel(covered)}
            hint={
              reserve.failed
                ? "A reserva não carregou."
                : (financeHint ??
                  (covered === null
                    ? reserve.data
                      ? "Com gastos em Finanças, a reserva vira meses de gasto real."
                      : "Cadastre a reserva de emergência para medir."
                    : "do seu gasto médio real"))
            }
            href={reserve.data || reserve.failed ? undefined : "/reserva"}
          />
          <Measure
            label="Proventos cobrem"
            value={coverage === null ? null : formatRate(coverage, hidden)}
            hint={
              income.failed
                ? "Os proventos não carregaram."
                : (financeHint ??
                  (coverage === null
                    ? "Precisa de gastos em Finanças e de proventos recebidos."
                    : `dos seus gastos médios (média de ${count(income.data?.average_months ?? 12, "mês fechado", "meses fechados")} de proventos)`))
            }
          />
        </dl>
        {average === null && !finance.failed && (
          <p className="text-muted text-sm">
            As medidas usam os meses já fechados de Finanças.{" "}
            <Link href="/financas" className="text-brand font-medium hover:underline">
              Abrir Finanças
            </Link>
          </p>
        )}
      </section>
      <GoalsCard
        current={{
          // Patrimônio só vale com todas as partes carregadas.
          net_worth: failed.length > 0 || (hasForeign && !quote) ? null : result.total,
          passive_income: income.data?.monthly_average ?? null,
        }}
        netWorthHistory={netWorthHistory}
        incomeMonths={incomeMonths}
        withoutDollars={withoutDollars}
        hidden={hidden}
      />
    </>
  );
}

function Measure({
  label,
  value,
  hint,
  href,
  term,
}: {
  label: string;
  /** Termo do glossário: põe o "?" ao lado do rótulo. */
  term?: GlossaryTerm;
  value: string | null;
  hint: string;
  href?: string;
}) {
  return (
    <div className="flex flex-col gap-0.5">
      <dt className="text-muted flex items-center gap-1.5 text-sm">
        {label}
        {term && <TermHint term={term} />}
      </dt>
      <dd className="text-xl font-semibold tabular-nums">{value ?? "—"}</dd>
      <dd className="text-muted text-xs">
        {href ? (
          <Link href={href} className="text-brand font-medium hover:underline">
            {hint}
          </Link>
        ) : (
          hint
        )}
      </dd>
    </div>
  );
}
