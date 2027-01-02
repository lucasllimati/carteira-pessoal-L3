"use client";

import Link from "next/link";
import { useState } from "react";

import { IndexChart } from "@/components/charts/index-chart";
import { Segmented } from "@/components/segmented";
import { BTN_LINK, CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import type { TreasuryRate, TreasuryRates } from "@/lib/api";
import { formatDate, formatMoney, formatMonth, toChartNumber } from "@/lib/format";
import { RATE_GROUPS, rateMove, ratesIn, rateText, type RateGroup } from "@/lib/treasury-rates";

/** A taxa de cada título, por tipo, e o caminho da taxa do escolhido. */
export function RatesCard({
  data,
  onRetry,
}: {
  data: TreasuryRates;
  onRetry?: () => Promise<void>;
}) {
  const [group, setGroup] = useState<RateGroup>("ipca");
  const [chosen, setChosen] = useState<string | null>(null);
  const items = ratesIn(data.items, group);
  const shown = items.find((item) => item.name === chosen) ?? items[0];
  return (
    <section aria-labelledby="taxas" className={CARD}>
      <div>
        <h2 id="taxas" className={CARD_TITLE}>
          Taxas para quem compra hoje
        </h2>
        <p className={SUBTITLE}>
          {data.on_date
            ? `Tesouro Direto, manhã de ${formatDate(data.on_date)}.`
            : "O Tesouro ainda não respondeu. A primeira leitura do dia pode levar alguns segundos."}
        </p>
      </div>
      {!data.on_date && onRetry && (
        <button type="button" onClick={() => void onRetry()} className={`${BTN_LINK} self-start`}>
          Tentar de novo
        </button>
      )}
      {data.on_date && (
        <>
          <Segmented
            label="Tipo de título"
            options={RATE_GROUPS}
            value={group}
            onChange={setGroup}
          />
          <p className="text-sm">{RATE_GROUPS.find((item) => item.value === group)?.about}</p>
          {items.length === 0 ? (
            <p className="text-muted text-sm">Nenhum título deste tipo com preço publicado.</p>
          ) : (
            <div
              role="region"
              tabIndex={0}
              aria-label="Taxas por título"
              className="focus-visible:outline-brand relative overflow-x-auto rounded-md focus-visible:outline-2"
            >
              <table className="w-full min-w-[36rem] text-left text-sm tabular-nums">
                <caption className="sr-only">
                  Taxa de hoje, mudança em pontos e preço de cada título
                </caption>
                <thead className="text-muted text-xs">
                  <tr>
                    {["Título", "Taxa ao ano", "No mês", "Em um ano", "Preço"].map((name, i) => (
                      <th
                        key={name}
                        scope="col"
                        className={`py-1.5 pr-3 font-medium last:pr-0 ${i ? "text-right" : ""}`}
                      >
                        {name}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {items.map((item) => (
                    <tr key={item.name} className="border-line border-t">
                      <th scope="row" className="py-1 pr-3 font-medium">
                        <button
                          type="button"
                          aria-pressed={item === shown}
                          onClick={() => setChosen(item.name)}
                          className={`${BTN_LINK} text-left`}
                        >
                          {item.name.replace("Tesouro ", "")}
                        </button>
                        <span className="text-muted block text-xs font-normal">
                          vence em {formatDate(item.maturity)}
                        </span>
                      </th>
                      <td className="py-1 pr-3 text-right font-semibold whitespace-nowrap">
                        {rateText(item.bond, item.rate)}
                      </td>
                      <td className="py-1 pr-3 text-right">
                        {rateMove(item.rate, item.last_month) ?? "—"}
                      </td>
                      <td className="py-1 pr-3 text-right">
                        {rateMove(item.rate, item.last_year) ?? "—"}
                      </td>
                      <td className="py-1 text-right">{formatMoney(item.price, "BRL")}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {shown && shown.history.length > 1 && <RateHistory item={shown} />}
          <p className="text-muted text-xs">
            Mudança em pontos percentuais desde o fim do mês passado e de um ano antes. Quando a
            taxa sobe, o preço de quem já tem o título cai; quem leva até o vencimento recebe a taxa
            da compra. As taxas mudam ao longo do dia: a que vale é a da sua corretora na hora.
          </p>
          <Link href="/renda-fixa/comparador" className={`${BTN_LINK} self-start`}>
            Comparar com CDB e LCI, depois do imposto
          </Link>
        </>
      )}
    </section>
  );
}

function RateHistory({ item }: { item: TreasuryRate }) {
  const values = item.history.map((point) => toChartNumber(point.rate));
  return (
    <div>
      <h3 className="mb-2 font-semibold">{item.name}, mês a mês</h3>
      <IndexChart
        dates={item.history.map((point) => point.date)}
        labels={item.history.map((point) => formatMonth(point.date.slice(0, 7)))}
        titles={item.history.map((point) => formatDate(point.date))}
        series={[
          {
            key: "rate",
            name: "Taxa ao ano",
            color: "var(--series-1)",
            main: true,
            values,
            texts: item.history.map((point) => rateText(item.bond, point.rate)),
          },
        ]}
        ariaLabel={`Taxa do ${item.name}`}
        heightClass="h-52"
        baseline={values[0]}
        rangeFloor={0.2}
        formatTick={(value) => `${value.toFixed(2).replace(".", ",")}%`}
        help={[
          "A taxa de compra no último dia publicado de cada mês, dos últimos três anos.",
          "A linha reta é a taxa no começo do gráfico.",
        ]}
      />
    </div>
  );
}
