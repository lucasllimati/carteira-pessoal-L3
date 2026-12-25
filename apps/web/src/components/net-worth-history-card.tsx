"use client";

import { ColumnChart } from "@/components/charts/column-chart";
import { StatRow } from "@/components/charts/stat-row";
import { LoadError } from "@/components/load-error";
import type { Resource } from "@/components/use-resource";
import * as api from "@/lib/api";
import type { CurrencySummary } from "@/lib/api";
import { formatCompactMoney, formatMoney, formatMonthLong, isNegative } from "@/lib/format";
import {
  hasNegativeTotal,
  lateSources,
  NET_WORTH_PARTS,
  netWorthBridge,
  netWorthChange,
  netWorthColumns,
} from "@/lib/net-worth-history";
import { Pulse } from "@/components/card";
import { CARD } from "./ui";

/** Patrimônio total em reais no fim de cada mês, nos últimos 12. Só leitura. */
export function NetWorthHistoryCard({
  hidden,
  summary,
  reserve,
  hasDollars = false,
  history,
}: {
  hidden: boolean;
  /** Resumo da carteira em reais, para ligar o histórico ao investido hoje. */
  summary?: CurrencySummary;
  /** Reserva em reais hoje: o histórico conta, o investido não. */
  reserve?: string;
  /** Há investimento, reserva ou conta em dólar, que o histórico não soma. */
  hasDollars?: boolean;
  /** Carregado pela página (a meta de patrimônio usa o mesmo): um pedido só por pessoa. */
  history: { state: Resource<api.NetWorthPoint[]>; reload: () => Promise<void> };
}) {
  const { state, reload } = history;
  const points = state.kind === "ready" ? state.data : [];
  const last = points.at(-1);
  const change = netWorthChange(points);
  const late = lateSources(points);
  const bridge = last && summary ? netWorthBridge(last, summary, reserve) : null;
  // Cor neutra, sem seta de ganho: com ações pelo custo, a variação é quase toda dinheiro
  // novo (aportes, saldos e cadastros), não rendimento. Pintar de verde parecia ganho.
  const delta = (amount: string) =>
    hidden ? (
      formatMoney(amount, "BRL", true)
    ) : (
      <span className="font-semibold tabular-nums">
        {isNegative(amount) ? "" : "+"}
        {formatMoney(amount, "BRL", false)}
      </span>
    );

  return (
    <section aria-labelledby="patrimonio-mensal" className={CARD}>
      <div>
        <h2 id="patrimonio-mensal" className="font-display text-lg font-semibold">
          Patrimônio mês a mês, pelo custo
        </h2>
        <p className="text-muted max-w-prose text-sm">
          Investimentos, renda fixa, reserva, contas e dívidas de cartão em reais, no fim de cada
          mês. Ações e fundos entram pelo custo (preço médio), sem a cotação; o que está no exterior
          fica de fora. Por isso, e por incluir contas arquivadas, pode diferir do patrimônio
          líquido de hoje.
        </p>
      </div>
      {state.kind === "loading" && (
        <Pulse label="Carregando o histórico do patrimônio…" className="bg-mist h-56 rounded-xl" />
      )}
      {state.kind === "error" && (
        <LoadError message={state.message} onRetry={reload} className="bg-mist" />
      )}
      {state.kind === "ready" && points.length === 0 && (
        <p className="text-muted text-sm">
          O histórico aparece depois do primeiro lançamento, saldo ou conta em reais.
        </p>
      )}
      {last && (
        <>
          {hasDollars && (
            <p className="bg-mist rounded-xl p-3 text-sm">
              O que você tem em dólar fica fora deste histórico. No patrimônio líquido acima ele
              entra, convertido em reais, quando há cotação.
            </p>
          )}
          <StatRow
            stats={[
              {
                label: "Agora",
                value: formatMoney(last.total, "BRL", hidden),
                note: formatMonthLong(last.month),
              },
              ...(change
                ? [
                    {
                      label: "Variação no mês",
                      value: delta(change.month),
                      note: "aportes e saldos, não rendimento",
                    },
                    {
                      label: "Variação no período",
                      value: delta(change.period),
                      note: `desde ${formatMonthLong(change.since)}`,
                    },
                  ]
                : []),
            ]}
          />
          {late.length > 0 && (
            <p className="bg-mist text-muted rounded-xl p-3 text-sm">
              {late.map((item) => `${item.label} desde ${formatMonthLong(item.month)}`).join("; ")}:
              esses valores entram no histórico só a partir dessa data, então o salto do mês vem do
              cadastro, não de rendimento.
            </p>
          )}
          {/* Oculto, a altura das barras entregaria a tendência, o tamanho e o sinal. */}
          {hidden ? (
            <p className="bg-mist text-muted rounded-xl p-4 text-sm">
              O gráfico some junto com os valores. Mostre os valores para vê-lo.
            </p>
          ) : (
            <ColumnChart
              ariaLabel="Patrimônio no fim de cada mês, com a bolsa pelo custo"
              columns={netWorthColumns(points, false)}
              diverging={hasNegativeTotal(points)}
              series={
                hasNegativeTotal(points)
                  ? [
                      { name: "Patrimônio", colorClass: "bg-series-1" },
                      { name: "Dívidas acima dos bens", colorClass: "bg-loss" },
                    ]
                  : [{ name: "Patrimônio", colorClass: "bg-series-1" }]
              }
              extraNames={NET_WORTH_PARTS}
              formatTick={(value) => formatCompactMoney(value, "BRL")}
            />
          )}
          {bridge && summary && (
            <details className="text-sm">
              <summary className="text-brand cursor-pointer font-medium">
                Por que difere do investido hoje?
              </summary>
              <ul className="divide-line mt-2 divide-y">
                <li className="flex justify-between gap-3 py-2">
                  <span>Total do histórico em {formatMonthLong(last.month)}</span>
                  <span className="tabular-nums">{formatMoney(last.total, "BRL", hidden)}</span>
                </li>
                {bridge.rows.map((row) => (
                  <li key={row.label} className="flex justify-between gap-3 py-2">
                    <span className="min-w-0">{row.label}</span>
                    <span className="tabular-nums">{delta(row.amount)}</span>
                  </li>
                ))}
                {Number(bridge.other) !== 0 && (
                  <li className="flex justify-between gap-3 py-2">
                    <span className="min-w-0">
                      Outras diferenças (contas arquivadas, o que está no exterior, o dia do mês)
                    </span>
                    <span className="tabular-nums">{delta(bridge.other)}</span>
                  </li>
                )}
                <li className="flex justify-between gap-3 py-2 font-semibold">
                  <span>Investido hoje (a mercado)</span>
                  <span className="tabular-nums">
                    {formatMoney(summary.net_worth, "BRL", hidden)}
                  </span>
                </li>
              </ul>
            </details>
          )}
          <p className="text-muted text-xs">
            {hidden ? "" : "Passe o mouse ou toque em um mês para ver a divisão. "}O mês atual vai
            até hoje.
          </p>
        </>
      )}
    </section>
  );
}
