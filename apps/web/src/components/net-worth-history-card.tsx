"use client";

import { ColumnChart } from "@/components/charts/column-chart";
import { StatRow } from "@/components/charts/stat-row";
import { SignedMoney } from "@/components/finance";
import { LoadError } from "@/components/load-error";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { formatCompactMoney, formatMoney, formatMonthLong } from "@/lib/format";
import {
  hasNegativeTotal,
  lateSources,
  NET_WORTH_PARTS,
  netWorthChange,
  netWorthColumns,
} from "@/lib/net-worth-history";

/** Patrimônio total em reais no fim de cada mês, nos últimos 12. Só leitura. */
export function NetWorthHistoryCard({ hidden }: { hidden: boolean }) {
  const { state, reload } = useResource(api.getNetWorthHistory);
  const points = state.kind === "ready" ? state.data : [];
  const last = points.at(-1);
  const change = netWorthChange(points);
  const late = lateSources(points);
  const delta = (amount: string) =>
    hidden ? (
      formatMoney(amount, "BRL", true)
    ) : (
      <SignedMoney
        amount={amount}
        currency="BRL"
        hidden={false}
        gainLabel="a mais"
        lossLabel="a menos"
      />
    );

  return (
    <section
      aria-labelledby="patrimonio-mensal"
      className="bg-surface flex flex-col gap-4 rounded-2xl p-5 sm:p-6"
    >
      <div>
        <h2 id="patrimonio-mensal" className="font-display text-lg font-semibold">
          Patrimônio mês a mês
        </h2>
        <p className="text-muted max-w-prose text-sm">
          Investimentos, renda fixa, contas e dívidas de cartão em reais, no fim de cada mês. Ações
          e fundos entram pelo custo (preço médio), sem a cotação; o que está no exterior fica de
          fora. Por isso, e por incluir contas arquivadas, pode diferir do patrimônio líquido de
          hoje.
        </p>
      </div>
      {state.kind === "loading" && <div className="bg-mist h-56 animate-pulse rounded-xl" />}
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
          <StatRow
            stats={[
              {
                label: "Agora",
                value: formatMoney(last.total, "BRL", hidden),
                note: formatMonthLong(last.month),
              },
              ...(change
                ? [
                    { label: "No mês", value: delta(change.month), note: "contra o mês anterior" },
                    {
                      label: "No período",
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
              ariaLabel="Patrimônio total no fim de cada mês"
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
          <p className="text-muted text-xs">
            {hidden ? "" : "Passe o mouse ou toque em um mês para ver a divisão. "}O mês atual vai
            até hoje.
          </p>
        </>
      )}
    </section>
  );
}
