"use client";

import { useCallback, useState } from "react";

import { Pulse } from "@/components/card";
import { ColumnChart } from "@/components/charts/column-chart";
import { LoadError } from "@/components/load-error";
import { ShowMore } from "@/components/show-more";
import { BTN_SECONDARY, CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import type { CurrencyCode } from "@/lib/format";
import { formatDate, formatPerUnit, toChartNumber } from "@/lib/format";
import { todayIso } from "@/lib/forms";
import { dividendYield } from "@/lib/fund-report";
import { count } from "@/lib/plural";
import { splitText, yearColumns } from "@/lib/public-history";

const PAGE = 8;

/**
 * O que o ativo pagou e desdobrou desde 2000, por ação, da B3 ou do exterior (Yahoo). É
 * informação pública: não usa a quantidade da pessoa e nada é gravado. Com as cotações
 * ligadas carrega sozinho; desligadas, só no clique (o código do ativo sai do computador).
 */
export function PublicHistoryCard({
  ticker,
  currency,
  quotes,
  price,
}: {
  ticker: string;
  currency: CurrencyCode;
  quotes: boolean;
  /** Cotação de hoje, para o percentual pago em 12 meses. */
  price: string | null;
}) {
  const [asked, setAsked] = useState(false);
  return (
    <section aria-labelledby="historico-publico" className={`${CARD} min-w-0`}>
      <div>
        <h2 id="historico-publico" className={CARD_TITLE}>
          O que o ativo já pagou
        </h2>
        <p className={SUBTITLE}>
          Proventos por ação e desdobramentos desde 2000, pelo Yahoo Finance. É o histórico público
          do ativo, sem contar a sua quantidade e antes de qualquer imposto.
        </p>
      </div>
      {quotes || asked ? (
        <Loaded ticker={ticker} currency={currency} price={price} />
      ) : (
        <div className="flex flex-wrap items-center gap-3">
          <button type="button" onClick={() => setAsked(true)} className={BTN_SECONDARY}>
            Buscar histórico
          </button>
          <p className="text-muted text-sm">Só o código do ativo vai para o Yahoo.</p>
        </div>
      )}
    </section>
  );
}

function Loaded({
  ticker,
  currency,
  price,
}: {
  ticker: string;
  currency: CurrencyCode;
  price: string | null;
}) {
  const load = useCallback(() => api.getAssetPublicHistory(ticker, currency), [ticker, currency]);
  const { state, reload } = useResource(load);
  if (state.kind === "loading") {
    return <Pulse label="Buscando o histórico…" className="bg-mist h-40 rounded-xl" />;
  }
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  return <PublicHistoryBody data={state.data} today={todayIso()} price={price} />;
}

export function PublicHistoryBody({
  data,
  today,
  price,
}: {
  data: api.AssetPublicHistory;
  today: string;
  price: string | null;
}) {
  const [limit, setLimit] = useState(PAGE);
  const { ticker, currency, dividends, splits, years } = data;
  const unit = (value: string) => formatPerUnit(value, currency, false);
  const yielded = dividendYield(data.last_12_months, price);
  const columns = yearColumns(years, Number(today.slice(0, 4)));
  return (
    <div className="flex flex-col gap-5">
      {dividends.length === 0 ? (
        <p className="text-sm">O Yahoo não tem nenhum provento de {ticker} desde 2000.</p>
      ) : (
        <>
          <p className="text-sm">
            Últimos 12 meses: <strong className="tabular-nums">{unit(data.last_12_months)}</strong>{" "}
            por unidade
            {yielded !== null && (
              <>
                , <strong className="tabular-nums">{yielded}</strong> do preço de hoje (dividend
                yield)
              </>
            )}
            .
          </p>
          <ColumnChart
            hidden={false}
            compare
            ariaLabel={`Proventos de ${ticker} por ação em cada ano`}
            series={[{ name: "Por ação no ano", colorClass: "bg-[var(--cat-1)]" }]}
            extraNames={["Pagamentos"]}
            formatTick={(value) => unit(String(value))}
            columns={columns.map((item) => ({
              key: String(item.year),
              label: String(item.year),
              title: String(item.year),
              values: [toChartNumber(item.per_share)],
              texts: [unit(item.per_share)],
              extras: [String(item.payments)],
            }))}
          />
          {splits.length > 0 && (
            <p className="text-muted text-xs">
              O gráfico conta em ações de hoje, para os anos poderem ser comparados. A lista mostra
              o valor por ação da época.
            </p>
          )}
          <div className="flex flex-col gap-2">
            <h3 className="text-sm font-semibold">
              {count(dividends.length, "provento")} por data-ex
            </h3>
            <ul className="divide-line divide-y text-sm">
              {dividends.slice(0, limit).map((item) => (
                <li key={item.ex_date} className="flex justify-between gap-4 py-1.5 tabular-nums">
                  <span>{formatDate(item.ex_date)}</span>
                  <span>{unit(item.per_share)}</span>
                </li>
              ))}
            </ul>
            {dividends.length > limit && (
              <ShowMore
                remaining={dividends.length - limit}
                onClick={() => setLimit(limit + PAGE * 5)}
              />
            )}
            <p className="text-muted text-xs">
              Data-ex: quem compra a partir dela já não recebe aquele provento. O Yahoo não informa
              o dia do pagamento nem os proventos anunciados que ainda vão acontecer.
            </p>
          </div>
        </>
      )}
      <div className="flex flex-col gap-2">
        <h3 className="text-sm font-semibold">Desdobramentos, grupamentos e bonificações</h3>
        {splits.length === 0 ? (
          <p className="text-muted text-sm">Nenhum desde 2000.</p>
        ) : (
          <ul className="divide-line divide-y text-sm">
            {splits.map((item) => (
              <li key={item.ex_date} className="flex justify-between gap-4 py-1.5 tabular-nums">
                <span>{formatDate(item.ex_date)}</span>
                <span>{splitText(item)}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
