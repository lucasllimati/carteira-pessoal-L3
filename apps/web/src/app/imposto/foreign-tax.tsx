"use client";

import { useCallback, useState } from "react";

import { SignedMoney } from "@/components/finance";
import { LoadError } from "@/components/load-error";
import { CARD, CARD_TITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { whenFree } from "@/lib/when-free";
import type { ForeignIncome, ForeignSale, ForeignTax } from "@/lib/api";
import { gapUpTo } from "@/lib/cost-gaps";
import { formatDate, formatMoney, formatQuantity } from "@/lib/format";

import { CheckTag, CostGapNotice } from "./cost-gap-notice";
import { ForeignAssetsCard } from "./foreign-assets";

const usd = (value: string, hidden: boolean) => formatMoney(value, "USD", hidden);
const brl = (value: string, hidden: boolean) => formatMoney(value, "BRL", hidden);
const ptax = (rate: string) => rate.replace(".", ",");
const TH = "py-1 pr-3 font-medium";
const TH_NUM = "py-1 pr-3 text-right font-medium";
const TD = "py-2 pr-3 align-top";
const TD_NUM = "py-2 pr-3 text-right align-top tabular-nums";

/** Exterior (Lei 14.754/2023): o ano em dólar e em reais, com a PTAX de cada valor. */
export function ForeignTaxPanel({ hidden }: { hidden: boolean }) {
  const [year, setYear] = useState<number | null>(null);
  const load = useCallback(() => whenFree(() => api.getForeignTax(year)), [year]);
  const report = useResource(load);

  if (report.state.kind === "loading") {
    return (
      <div role="status" aria-busy="true" className="flex flex-col gap-6">
        <span className="sr-only">Carregando o exterior…</span>
        <div className="bg-surface h-48 animate-pulse rounded-2xl" />
        <div className="bg-surface h-64 animate-pulse rounded-2xl" />
      </div>
    );
  }
  if (report.state.kind === "error") {
    return <LoadError message={report.state.message} onRetry={report.reload} />;
  }
  const data = report.state.data;
  const switching = year !== null && year !== data.year;
  return (
    <div className="flex flex-col gap-6" aria-busy={switching}>
      {switching && (
        <p role="status" className="text-muted text-sm">
          Carregando {year}…
        </p>
      )}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-muted max-w-prose text-sm">
          Ações, ETFs e REITs negociados em dólar, no ano-calendário {data.year}. O imposto do
          exterior é anual: vai na declaração entregue em {data.year + 1}, sem DARF mensal.
        </p>
        <div role="group" aria-label="Ano-calendário do exterior" className="flex flex-wrap gap-2">
          {data.years.map((y) => (
            <button
              key={y}
              type="button"
              aria-pressed={y === data.year}
              onClick={() => setYear(y)}
              className={`focus-visible:outline-brand rounded-full border px-3 py-1.5 text-sm focus-visible:outline-2 ${
                y === data.year
                  ? "bg-accent text-on-accent border-transparent font-semibold"
                  : "border-line text-muted hover:text-ink"
              }`}
            >
              {y}
            </button>
          ))}
        </div>
      </div>
      <CostGapNotice gaps={data.cost_gaps} year={data.year} />
      {data.unavailable !== null ? (
        <p role="alert" className="bg-warn-bg text-warn-ink rounded-2xl p-4 text-sm">
          Não deu para calcular {data.year}: {data.unavailable}
        </p>
      ) : (
        data.totals && <SummaryCard data={data} totals={data.totals} hidden={hidden} />
      )}
      {data.sales.length > 0 && <SalesCard sales={data.sales} year={data.year} hidden={hidden} />}
      {data.income.length > 0 && (
        <IncomeCard income={data.income} year={data.year} hidden={hidden} />
      )}
      {data.holdings.length > 0 && (
        <ForeignAssetsCard
          holdings={data.holdings}
          year={data.year}
          confirmed={data.codes_confirmed}
          hidden={hidden}
        />
      )}
      {data.unavailable === null &&
        data.sales.length === 0 &&
        data.income.length === 0 &&
        data.holdings.length === 0 && (
          <p className="text-muted text-sm">
            Nenhum ativo do exterior em carteira, vendido ou com provento em {data.year}.
          </p>
        )}
      {data.skipped.length > 0 && (
        <section aria-labelledby="exterior-fora" className={CARD}>
          <h2 id="exterior-fora" className={CARD_TITLE}>
            Fora desta conta
          </h2>
          <ul className="flex flex-col gap-2 text-sm">
            {data.skipped.map((item) => (
              <li key={`${item.ticker}-${item.reason}`}>
                <strong>{item.ticker}</strong>: {item.reason}
              </li>
            ))}
          </ul>
        </section>
      )}
      <footer className="text-muted flex flex-col gap-2 text-xs">
        <ul className="flex list-disc flex-col gap-1 pl-4">
          {data.notes.map((note) => (
            <li key={note}>{note}</li>
          ))}
        </ul>
        <p>{data.disclaimer}</p>
        <details>
          <summary className="cursor-pointer font-semibold">Fontes das regras</summary>
          <ul className="mt-2 flex flex-col gap-1">
            {data.sources.map((source) => (
              <li key={source.citation}>
                <a
                  href={source.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-brand underline-offset-4 hover:underline"
                >
                  {source.citation}
                </a>
              </li>
            ))}
          </ul>
        </details>
      </footer>
    </div>
  );
}

function SummaryCard({
  data,
  totals,
  hidden,
}: {
  data: ForeignTax;
  totals: api.ForeignTotals;
  hidden: boolean;
}) {
  const rows: [string, string][] = [
    ["Perda de anos anteriores", brl(totals.loss_before, hidden)],
    ["Base de cálculo", brl(totals.base, hidden)],
    [
      `Imposto (${data.rate_pct.replace(/\.00$/, "").replace(".", ",")}%)`,
      brl(totals.tax_before_credit, hidden),
    ],
    ["Imposto pago lá fora que abate", brl(totals.credit, hidden)],
    ["Perda que fica para o próximo ano", brl(totals.loss_after, hidden)],
  ];
  return (
    <section aria-labelledby="exterior-resumo" className={CARD}>
      <h2 id="exterior-resumo" className={CARD_TITLE}>
        Imposto do exterior em {data.year}
      </h2>
      <div className="flex flex-wrap items-end gap-x-10 gap-y-4">
        <div>
          <p className="text-muted text-sm">
            A pagar no ajuste anual
            {gapUpTo(data.cost_gaps, data.year) && <CheckTag />}
          </p>
          <p className="font-display text-3xl font-semibold tabular-nums">
            {brl(totals.tax_due, hidden)}
          </p>
        </div>
        <div>
          <p className="text-muted text-sm">Resultado do ano (vendas e proventos)</p>
          <p className="flex flex-wrap gap-x-3 text-lg font-semibold tabular-nums">
            <SignedMoney amount={totals.result_usd} currency="USD" hidden={hidden} />
            <SignedMoney amount={totals.result_brl} currency="BRL" hidden={hidden} />
          </p>
        </div>
      </div>
      <dl className="grid gap-x-6 gap-y-2 text-sm sm:grid-cols-2">
        {rows.map(([label, value]) => (
          <div key={label} className="border-line flex justify-between gap-3 border-b pb-2">
            <dt className="text-muted">{label}</dt>
            <dd className="font-medium tabular-nums">{value}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

function SalesCard({
  sales,
  year,
  hidden,
}: {
  sales: ForeignSale[];
  year: number;
  hidden: boolean;
}) {
  return (
    <section aria-labelledby="exterior-vendas" className={CARD}>
      <h2 id="exterior-vendas" className={CARD_TITLE}>
        Vendas
      </h2>
      {/* relative: a legenda sr-only (absoluta) fica dentro da rolagem. */}
      <div
        role="region"
        tabIndex={0}
        aria-label={`Vendas no exterior em ${year}`}
        className="focus-visible:outline-brand relative overflow-x-auto rounded-md focus-visible:outline-2"
      >
        <table className="w-full min-w-[52rem] text-left text-sm">
          <caption className="sr-only">Vendas no exterior em {year}, em dólar e em reais</caption>
          <thead className="text-muted text-xs">
            <tr>
              <th scope="col" className={TH}>
                Data
              </th>
              <th scope="col" className={TH}>
                Ativo
              </th>
              <th scope="col" className={TH_NUM}>
                Quantidade
              </th>
              <th scope="col" className={TH_NUM}>
                Venda
              </th>
              <th scope="col" className={TH_NUM}>
                Custo
              </th>
              <th scope="col" className={TH_NUM}>
                Resultado
              </th>
              <th scope="col" className={TH_NUM}>
                PTAX venda
              </th>
            </tr>
          </thead>
          <tbody>
            {sales.map((sale, index) => (
              <tr key={`${sale.date}-${sale.ticker}-${index}`} className="border-line border-t">
                <td className={TD}>{formatDate(sale.date)}</td>
                <td className={TD}>
                  {sale.ticker}
                  {sale.cost_pending && (
                    <span className="text-warn-ink block text-xs">custo a informar</span>
                  )}
                </td>
                <td className={TD_NUM}>{formatQuantity(sale.quantity, hidden)}</td>
                <td className={TD_NUM}>
                  <Pair usd={sale.proceeds_usd} brl={sale.proceeds_brl} hidden={hidden} />
                </td>
                <td className={TD_NUM}>
                  <Pair usd={sale.cost_usd} brl={sale.cost_brl} hidden={hidden} />
                </td>
                <td className={TD_NUM}>
                  <SignedMoney amount={sale.profit_usd} currency="USD" hidden={hidden} />
                  <span className="block">
                    <SignedMoney amount={sale.profit_brl} currency="BRL" hidden={hidden} />
                  </span>
                </td>
                <td className={TD_NUM}>
                  <Rate rate={sale.ptax} day={sale.ptax_date} wanted={sale.date} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function IncomeCard({
  income,
  year,
  hidden,
}: {
  income: ForeignIncome[];
  year: number;
  hidden: boolean;
}) {
  const unknown = income.some((item) => !item.withheld_known);
  return (
    <section aria-labelledby="exterior-proventos" className={CARD}>
      <h2 id="exterior-proventos" className={CARD_TITLE}>
        Proventos
      </h2>
      <div
        role="region"
        tabIndex={0}
        aria-label={`Proventos do exterior em ${year}`}
        className="focus-visible:outline-brand relative overflow-x-auto rounded-md focus-visible:outline-2"
      >
        <table className="w-full min-w-[48rem] text-left text-sm">
          <caption className="sr-only">
            Proventos do exterior em {year}, em dólar e em reais
          </caption>
          <thead className="text-muted text-xs">
            <tr>
              <th scope="col" className={TH}>
                Pagamento
              </th>
              <th scope="col" className={TH}>
                Ativo
              </th>
              <th scope="col" className={TH_NUM}>
                Bruto
              </th>
              <th scope="col" className={TH_NUM}>
                Retido lá fora
              </th>
              <th scope="col" className={TH_NUM}>
                Abate aqui
              </th>
              <th scope="col" className={TH_NUM}>
                PTAX
              </th>
            </tr>
          </thead>
          <tbody>
            {income.map((item, index) => (
              <tr key={`${item.date}-${item.ticker}-${index}`} className="border-line border-t">
                <td className={TD}>{formatDate(item.date)}</td>
                <td className={TD}>{item.ticker}</td>
                <td className={TD_NUM}>
                  <Pair usd={item.gross_usd} brl={item.gross_brl} hidden={hidden} />
                </td>
                <td className={TD_NUM}>
                  {item.withheld_known ? (
                    <Pair usd={item.withheld_usd} brl={item.withheld_brl} hidden={hidden} />
                  ) : (
                    <span className="text-muted">não informado</span>
                  )}
                </td>
                <td className={TD_NUM}>{brl(item.credit, hidden)}</td>
                <td className={TD_NUM}>
                  <span className="block">
                    venda <Rate rate={item.ptax} day={item.ptax_date} wanted={item.date} />
                  </span>
                  {item.ptax_buy !== null && item.ptax_buy_date !== null && (
                    <span className="block">
                      compra{" "}
                      <Rate rate={item.ptax_buy} day={item.ptax_buy_date} wanted={item.date} />
                    </span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {unknown && (
        <p className="text-muted text-sm">
          Sem o imposto retido, o valor recebido conta como bruto e nada abate. Em Proventos, edite
          o lançamento em dólar e informe o imposto retido lá fora.
        </p>
      )}
    </section>
  );
}

function Pair({ usd: dollars, brl: reais, hidden }: { usd: string; brl: string; hidden: boolean }) {
  return (
    <>
      <span className="block">{usd(dollars, hidden)}</span>
      <span className="text-muted block">{brl(reais, hidden)}</span>
    </>
  );
}

function Rate({ rate, day, wanted }: { rate: string; day: string; wanted: string }) {
  return (
    <>
      {ptax(rate)}
      {day !== wanted && <span className="text-muted block text-xs">de {formatDate(day)}</span>}
    </>
  );
}
