"use client";

import { useCallback, useState } from "react";

import { Pulse } from "@/components/card";
import { LoadError } from "@/components/load-error";
import { Segmented } from "@/components/segmented";
import { CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { type FinanceCategory, shiftMonth } from "@/lib/finance";
import { formatMoney, formatMonthLong, formatShare, toChartNumber } from "@/lib/format";
import { type FlowPart, moneyFlow, yearSoFar } from "@/lib/money-flow";
import { count } from "@/lib/plural";
import { whenFree } from "@/lib/when-free";

type Period = "month" | "year";

/** Do salário ao investimento: para onde foi o que entrou, no mês ou no ano até ele. */
export function FlowCard({
  month,
  flow,
  categories,
  withInvested,
  hidden,
}: {
  month: string;
  /** O mês escolhido, já carregado pelo fechamento. */
  flow: Parameters<typeof moneyFlow>[0];
  categories: FinanceCategory[];
  /** O aporte é da carteira em uso, e o salário, da pessoa: só comparáveis na principal. */
  withInvested: boolean;
  hidden: boolean;
}) {
  const [period, setPeriod] = useState<Period>("month");
  return (
    <section aria-labelledby="fech-fluxo" className={CARD}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id="fech-fluxo" className={CARD_TITLE}>
            Do salário ao investimento
          </h2>
          <p className={SUBTITLE}>Para onde foi o que entrou.</p>
        </div>
        <div className="print:hidden">
          <Segmented
            label="Período do fluxo"
            value={period}
            onChange={setPeriod}
            options={[
              { value: "month", label: "No mês" },
              { value: "year", label: "No ano" },
            ]}
          />
        </div>
      </div>
      {period === "month" ? (
        <FlowBars flow={withInvested ? flow : { ...flow, invested: null }} hidden={hidden} />
      ) : (
        <YearFlow
          key={month}
          month={month}
          categories={categories}
          withInvested={withInvested}
          hidden={hidden}
        />
      )}
    </section>
  );
}

function YearFlow({
  month,
  categories,
  withInvested,
  hidden,
}: {
  month: string;
  categories: FinanceCategory[];
  withInvested: boolean;
  hidden: boolean;
}) {
  const load = useCallback(async () => {
    // `closed` são os 12 meses antes do pedido: pedir o mês seguinte inclui o escolhido.
    const [summary, history, plan] = await Promise.all([
      api.getFinanceSummary(shiftMonth(month, 1)),
      api.getSpendingHistory(month),
      whenFree(() => api.getContributionPlan(month)),
    ]);
    return { flows: summary.closed, history, plan };
  }, [month]);
  const { state, reload } = useResource(load);
  if (state.kind === "loading") {
    return <Pulse label="Somando o ano…" className="bg-mist h-40 rounded-xl" />;
  }
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  const names = new Map(categories.map((c) => [c.id, c.name]));
  const { months, flow } = yearSoFar({
    month,
    flows: state.data.flows,
    history: state.data.history,
    contribution: state.data.plan.find((p) => p.currency === "BRL")?.months ?? [],
    name: (id) => (id === null ? "Sem categoria" : (names.get(id) ?? "Categoria apagada")),
  });
  return (
    <>
      <p className="text-muted text-sm">
        Janeiro a {formatMonthLong(month)}: {count(months, "mês", "meses")} com movimento.
      </p>
      <FlowBars flow={withInvested ? flow : { ...flow, invested: null }} hidden={hidden} />
    </>
  );
}

export function FlowBars({
  flow,
  hidden,
}: {
  flow: Parameters<typeof moneyFlow>[0];
  hidden: boolean;
}) {
  const { income, spent, invested, kept } = moneyFlow(flow);
  return (
    <dl className="flex flex-col gap-2.5 text-sm">
      <Row
        part={{ key: "in", label: "Entrou", total: income, share: "100.0" }}
        hidden={hidden}
        strong
      />
      {spent.map((part) => (
        <Row key={part.key} part={part} hidden={hidden} color="var(--series-2)" />
      ))}
      {invested && <Row part={invested} hidden={hidden} strong />}
      <Row part={kept} hidden={hidden} strong={!kept.total.startsWith("-")} color="var(--muted)" />
    </dl>
  );
}

function Row({
  part,
  hidden,
  strong = false,
  color = "var(--chart)",
}: {
  part: FlowPart;
  hidden: boolean;
  strong?: boolean;
  color?: string;
}) {
  const width =
    hidden || part.share === null ? 0 : Math.min(100, Math.max(0, toChartNumber(part.share)));
  return (
    <div className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-3 gap-y-1">
      <dt className={strong ? "font-semibold" : ""}>{part.label}</dt>
      <dd className={`text-right tabular-nums ${strong ? "font-semibold" : ""}`}>
        {formatMoney(part.total.replace("-", ""), "BRL", hidden)}
        {part.share !== null && part.key !== "in" && !part.total.startsWith("-") && (
          <span className="text-muted font-normal"> · {formatShare(part.share, hidden)}</span>
        )}
      </dd>
      <dd aria-hidden="true" className="bg-mist col-span-2 h-2 overflow-hidden rounded-full">
        <span
          className="block h-full rounded-full"
          style={{ width: `${width}%`, background: color }}
        />
      </dd>
    </div>
  );
}
