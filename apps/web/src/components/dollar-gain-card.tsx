"use client";

import { useCallback } from "react";

import { SignedMoney } from "@/components/finance";
import { LoadError } from "@/components/load-error";
import { CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import type { Position } from "@/lib/api";
import { isRate } from "@/lib/decimal";
import { type DollarGain, dollarGains, dollarGainTotal } from "@/lib/dollar-gain";
import { formatMoney } from "@/lib/format";

const rateText = (rate: string | null) => (rate === null ? "—" : `R$ ${rate.replace(".", ",")}`);

/**
 * Ganho do ativo × ganho do dólar, por ativo do exterior, em reais, com o dólar médio das
 * compras. Na tela do ativo, uma linha só. Some sem nada em dólar.
 */
export function DollarGainCard({
  positions,
  hidden,
}: {
  positions: readonly Position[];
  hidden: boolean;
}) {
  const mine = positions.filter((p) => p.currency === "USD");
  if (mine.length === 0) return null;
  return <Loaded positions={mine} hidden={hidden} />;
}

function Loaded({ positions, hidden }: { positions: Position[]; hidden: boolean }) {
  const load = useCallback(() => Promise.all([api.getDollarCosts(), api.getPtax()]), []);
  const { state, reload } = useResource(load);
  return (
    <section aria-labelledby="ganho-dolar" className={`${CARD} min-w-0`}>
      <div>
        <h2 id="ganho-dolar" className={CARD_TITLE}>
          Ganho do ativo e ganho do dólar
        </h2>
        <p className={SUBTITLE}>
          Em reais: quanto veio do preço e quanto veio do dólar, desde as suas compras. Cada compra
          entra pelo dólar do dia dela (PTAX de venda). Sem proventos.
        </p>
      </div>
      {state.kind === "loading" && <p className="text-muted text-sm">Buscando as cotações…</p>}
      {state.kind === "error" && <LoadError message={state.message} onRetry={reload} />}
      {state.kind === "ready" && (
        <DollarGainBody
          positions={positions}
          costs={state.data[0].items}
          unavailable={state.data[0].unavailable}
          rate={state.data[1].rate}
          hidden={hidden}
        />
      )}
    </section>
  );
}

export function DollarGainBody({
  positions,
  costs,
  unavailable,
  rate,
  hidden,
}: {
  positions: readonly Position[];
  costs: api.DollarCost[];
  unavailable: string | null;
  rate: string | null;
  hidden: boolean;
}) {
  if (unavailable !== null || rate === null || !isRate(rate)) {
    return (
      <p className="text-muted text-sm">
        {unavailable ?? "Sem cotação do dólar agora. Tente de novo mais tarde."}
      </p>
    );
  }
  const rows = dollarGains(positions, costs, rate);
  if (rows.length === 0) {
    return <p className="text-muted text-sm">Ligue as cotações para ver o ganho.</p>;
  }
  const total = dollarGainTotal(rows, costs);
  const left = positions.filter((p) => !rows.some((r) => r.ticker === p.ticker));
  const cells = (row: Omit<DollarGain, "ticker" | "pending">) => (
    <>
      {[row.fromPrice, row.fromDollar, row.total].map((amount, i) => (
        <td key={i} className="py-2.5 pl-3 text-right whitespace-nowrap">
          <SignedMoney amount={amount} currency="BRL" hidden={hidden} />
        </td>
      ))}
      <td className="py-2.5 pl-3 text-right whitespace-nowrap">
        {formatMoney(row.cost, "BRL", hidden)}
      </td>
      <td className="py-2.5 pl-3 text-right whitespace-nowrap">{rateText(row.averageRate)}</td>
    </>
  );
  return (
    <>
      <div
        tabIndex={0}
        role="region"
        aria-label="Ganho do ativo e do dólar (role para os lados)"
        className="focus-visible:outline-brand relative overflow-x-auto rounded-lg focus-visible:outline-2"
      >
        <table className="w-full min-w-[42rem] text-sm tabular-nums">
          <thead className="text-muted text-xs">
            <tr>
              <th scope="col" className="py-2 text-left font-medium">
                Ativo
              </th>
              {["Do preço", "Do dólar", "Ganho total", "Aplicado", "Dólar médio"].map((name) => (
                <th key={name} scope="col" className="py-2 pl-3 text-right font-medium">
                  {name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-line divide-y">
            {rows.map((row) => (
              <tr key={row.ticker}>
                <th scope="row" className="py-2.5 text-left font-semibold">
                  {row.ticker}
                </th>
                {cells(row)}
              </tr>
            ))}
            {rows.length > 1 && (
              <tr className="font-semibold">
                <th scope="row" className="py-2.5 text-left">
                  Total
                </th>
                {cells(total)}
              </tr>
            )}
          </tbody>
        </table>
      </div>
      <p className="text-muted text-xs">
        Dólar de hoje: {rateText(rate)}. Acima do seu dólar médio, o câmbio ajudou; abaixo,
        atrapalhou.
        {rows.some((r) => r.pending) && " Há ativo com custo incompleto: o ganho dele pode mudar."}
        {left.length > 0 && ` Sem cotação ou custo: ${left.map((p) => p.ticker).join(", ")}.`}
      </p>
    </>
  );
}
