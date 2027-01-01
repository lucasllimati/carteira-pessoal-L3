"use client";

import { IndexChart } from "@/components/charts/index-chart";
import { LoadError } from "@/components/load-error";
import { BTN_SECONDARY, CARD, CARD_TITLE, NOTICE, SUBTITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { cashFixes } from "@/lib/cash-ahead";
import {
  formatCompactMoney,
  formatDate,
  formatDay,
  formatMoney,
  toChartNumber,
} from "@/lib/format";

import type { TabName } from "./finance-view";

const loadAhead = () => api.getCashAhead();

/** O dinheiro da conta nos próximos dias, só com o que já tem dia marcado. */
export function CashAheadCard({
  hidden,
  onOpen,
}: {
  hidden: boolean;
  onOpen: (tab: TabName) => void;
}) {
  const { state, reload } = useResource(loadAhead);
  if (state.kind === "loading")
    return (
      <div role="status" className="bg-surface h-40 animate-pulse rounded-2xl">
        <span className="sr-only">Calculando os próximos dias…</span>
      </div>
    );
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  return state.data && <CashAhead data={state.data} hidden={hidden} onOpen={onOpen} />;
}

export function CashAhead({
  data,
  hidden,
  onOpen,
}: {
  data: api.CashAhead;
  hidden: boolean;
  onOpen: (tab: TabName) => void;
}) {
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  const busy = data.days.filter((day) => day.items.length > 0);
  const last = data.days[data.days.length - 1];
  const fixes = cashFixes(data, money);
  return (
    <section aria-labelledby="proximos-dias" className={CARD}>
      <div>
        <h2 id="proximos-dias" className={CARD_TITLE}>
          {data.short_on
            ? `Pode faltar dinheiro em ${formatDate(data.short_on)}`
            : "O dinheiro dá para as contas marcadas"}
        </h2>
        <p className={SUBTITLE}>
          {data.short_on
            ? `Faltam ${money(data.missing)} no pior dia.`
            : `Sobram ${money(last?.balance ?? data.start)} em ${formatDate(last?.day ?? "")}.`}{" "}
          Conta corrente e dinheiro, com recorrentes, faturas e lançamentos futuros. O gasto do dia
          a dia não está aqui, nem o que te devem.
        </p>
      </div>
      {fixes.length > 0 && (
        <div className={`${NOTICE} flex flex-col gap-3`}>
          <p className="font-medium">O que resolveria</p>
          <ul className="flex flex-col gap-2">
            {fixes.map((fix) => (
              <li key={fix.text} className="flex flex-wrap items-center justify-between gap-2">
                <span className="min-w-0 flex-1 basis-56">{fix.text}</span>
                {fix.tab && (
                  <button
                    type="button"
                    onClick={() => fix.tab && onOpen(fix.tab)}
                    className={BTN_SECONDARY}
                  >
                    {fix.action}
                  </button>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
      {busy.length === 0 ? (
        <p className="text-muted text-sm">
          Nenhuma conta marcada para os próximos dias. Cadastre o aluguel, a internet e o salário
          como lançamentos que se repetem para o app avisar antes.
        </p>
      ) : (
        <>
          {!hidden && (
            <IndexChart
              dates={data.days.map((d) => d.day)}
              labels={data.days.map((d) => `${d.day.slice(8)}/${d.day.slice(5, 7)}`)}
              titles={data.days.map((d) => formatDay(d.day))}
              series={[
                {
                  key: "previsto",
                  name: "Saldo previsto",
                  color: "var(--series-1)",
                  main: true,
                  values: data.days.map((d) => toChartNumber(d.balance)),
                  texts: data.days.map((d) => money(d.balance)),
                },
              ]}
              ariaLabel="Saldo previsto nos próximos dias"
              heightClass="h-40"
              baseline={0}
              formatTick={(value) => formatCompactMoney(value, "BRL", hidden)}
            />
          )}
          <ul className="divide-line divide-y text-sm">
            {busy.map((day) =>
              day.items.map((item, index) => (
                <li
                  key={`${day.day}-${index}`}
                  className="flex items-baseline justify-between gap-4 py-2"
                >
                  <span className="min-w-0 break-words">
                    {item.name}
                    <span className="text-muted"> em {formatDate(day.day)}</span>
                  </span>
                  <span
                    className={`shrink-0 tabular-nums ${item.amount.startsWith("-") ? "" : "text-gain"}`}
                  >
                    {money(item.amount)}
                  </span>
                </li>
              )),
            )}
          </ul>
        </>
      )}
    </section>
  );
}
