"use client";

import { useMoneyView } from "@/components/use-money-view";
import { MoneyFilter } from "@/components/currency-switch";
import { sharedViewInReais } from "@/lib/in-reais";
import { useCallback, useState } from "react";

import { AssetName } from "@/components/asset-name";
import { ColumnChart } from "@/components/charts/column-chart";
import { StatRow } from "@/components/charts/stat-row";
import { SignedMoney } from "@/components/finance";
import { KIND_LABEL } from "@/components/income-form";
import { LoadError } from "@/components/load-error";
import { usePortfolio } from "@/components/portfolio-provider";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { CLASS_LABEL } from "@/lib/classes";
import { classShares, positionRows, receivedMonths, shareCurrencies } from "@/lib/family";
import { currentMonth } from "@/lib/finance";
import {
  formatCompactMoney,
  formatDate,
  formatMoney,
  formatMonth,
  formatMonthLong,
  formatQuantity,
  formatShare,
  toChartNumber,
} from "@/lib/format";
import { todayIso } from "@/lib/forms";
import { estimatedNote } from "@/lib/income-story";
import { count } from "@/lib/plural";
import { BTN_SECONDARY, CARD } from "@/components/ui";

import { SharedFinanceView } from "./shared-finance";

const LATEST = 10;

/** A carteira de outra pessoa, só para ver. Cada carga conta como uma abertura. */
export function SharedPortfolio({ share, onBack }: { share: api.Received; onBack: () => void }) {
  // Não usa a escolha geral de cotações: aqui os códigos são de outra pessoa.
  const [quotes, setQuotes] = useState(false);
  // Finanças só carrega ao pedir: cada carga fica registrada na conta do dono.
  const [finance, setFinance] = useState(false);
  const load = useCallback(() => api.getSharedView(share.id, quotes), [share.id, quotes]);
  const { state, reload } = useResource(load);

  return (
    <div className="flex flex-col gap-5">
      <h1 className="sr-only">Carteira compartilhada</h1>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0">
          <p className="font-display text-2xl font-semibold break-words">{share.portfolio_name}</p>
          <p className="text-muted text-sm break-all">de {share.owner_email} · só para ver</p>
        </div>
        <div className="flex flex-wrap gap-2">
          {share.allow_finance && (
            <button
              type="button"
              onClick={() => setFinance(!finance)}
              // A API atende uma leitura por vez.
              disabled={state.kind === "loading"}
              className={BTN_SECONDARY}
            >
              {finance ? "Ver carteira" : "Ver Finanças"}
            </button>
          )}
          {share.allow_quotes && !finance && (
            <button
              type="button"
              aria-pressed={quotes}
              onClick={() => setQuotes(!quotes)}
              className={BTN_SECONDARY}
            >
              {quotes ? "Ver pelo custo" : "Ver com cotações"}
            </button>
          )}
          <button type="button" onClick={onBack} className={BTN_SECONDARY}>
            Voltar
          </button>
        </div>
      </div>
      {finance && <SharedFinanceView shareId={share.id} />}
      {!finance && state.kind === "loading" && (
        <div role="status" aria-label="Carregando a carteira" className="animate-pulse">
          <div className="bg-surface h-72 rounded-2xl" />
        </div>
      )}
      {!finance && state.kind === "error" && <LoadError message={state.message} onRetry={reload} />}
      {!finance && state.kind === "ready" && <Content view={state.data} />}
    </div>
  );
}

function Content({ view }: { view: api.SharedView }) {
  const { hidden } = usePortfolio();
  const currencies = shareCurrencies({
    positions: view.portfolio.positions,
    holdings: view.portfolio.holdings,
    income: view.income.summary,
  });
  const filter = useMoneyView(currencies);
  const { currency, rate } = filter;
  // Tela só de leitura: em "Tudo", cada linha também sai em reais.
  const { portfolio, income } = rate ? sharedViewInReais(view, rate) : view;
  if (currencies.length === 0) {
    return <p className={`${CARD} text-muted text-sm`}>Esta carteira ainda está vazia.</p>;
  }

  const money = (value: string) => formatMoney(value, currency, hidden);
  const summary = portfolio.summary.find((s) => s.currency === currency);
  const received = income.summary.find((s) => s.currency === currency);
  const rows = positionRows(portfolio.positions, currency);
  const holdings = portfolio.holdings.filter((h) => h.currency === currency && !h.closed);
  const months = receivedMonths(income.months, currency, currentMonth());
  const today = todayIso();
  const latest = income.events
    .filter((e) => e.currency === currency && e.pay_date <= today)
    .sort((a, b) => b.pay_date.localeCompare(a.pay_date))
    .slice(0, LATEST);

  return (
    <>
      <MoneyFilter view={filter} />
      <div className={CARD}>
        <StatRow
          stats={[
            { label: "Investido hoje", value: summary ? money(summary.net_worth) : "—" },
            { label: "Valor aplicado (custo)", value: summary ? money(summary.total_cost) : "—" },
            {
              label: "Ganho no papel",
              value:
                summary?.unrealized_profit != null ? (
                  <SignedMoney
                    amount={summary.unrealized_profit}
                    currency={currency}
                    hidden={hidden}
                  />
                ) : (
                  "—"
                ),
              note: summary?.unrealized_profit != null ? undefined : "precisa de cotações",
            },
            {
              label: "Proventos em 12 meses fechados",
              value: received ? money(received.last_12_months) : "—",
              note: received
                ? [
                    estimatedNote(received.estimated_12_months, money),
                    `média por mês: ${money(received.monthly_average)}${
                      received.average_months < 12
                        ? ` (${count(received.average_months, "mês", "meses")})`
                        : ""
                    }`,
                  ]
                    .filter(Boolean)
                    .join(" · ")
                : undefined,
            },
          ]}
        />
      </div>

      {rows.length > 0 && (
        <section aria-labelledby="compartilhada-classes" className={CARD}>
          <h2 id="compartilhada-classes" className="font-display text-lg font-semibold">
            Ativos por classe
          </h2>
          <ul className="flex flex-col gap-3">
            {classShares(rows).map((slice) => (
              <li key={slice.assetClass} className="flex flex-col gap-1 text-sm">
                <p className="flex items-baseline justify-between gap-3">
                  <span className="font-semibold">{CLASS_LABEL[slice.assetClass]}</span>
                  <span className="tabular-nums">
                    {money(slice.value)} · {formatShare(slice.share, hidden)}
                  </span>
                </p>
                <span aria-hidden="true" className="bg-mist h-1.5 rounded-full">
                  <span
                    className="bg-brand block h-full rounded-full"
                    style={{ width: `${hidden ? 0 : toChartNumber(slice.share)}%` }}
                  />
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section aria-labelledby="compartilhada-ativos" className={CARD}>
        <h2 id="compartilhada-ativos" className="font-display text-lg font-semibold">
          Ativos
        </h2>
        {rows.length === 0 ? (
          <p className="text-muted text-sm">Nenhum ativo nesta moeda.</p>
        ) : (
          <ul className="divide-line flex flex-col divide-y">
            {rows.map((p) => (
              <li key={p.ticker} className="flex flex-col gap-1 py-3 first:pt-0 last:pb-0">
                <div className="flex items-baseline justify-between gap-3">
                  <div className="min-w-0 font-semibold">
                    {p.ticker}{" "}
                    <span className="text-muted text-sm font-normal">
                      {CLASS_LABEL[p.asset_class]}
                    </span>
                    <AssetName name={p.name} ticker={p.ticker} />
                  </div>
                  <p className="font-semibold tabular-nums">{money(p.value)}</p>
                </div>
                <p className="text-muted text-sm tabular-nums">
                  {formatQuantity(p.quantity, hidden)} × preço médio {money(p.average_cost)} ·{" "}
                  {formatShare(p.weight_pct, hidden)} da carteira · proventos{" "}
                  {money(p.income_received)}
                  {p.quoted ? "" : " · pelo custo"}
                </p>
              </li>
            ))}
          </ul>
        )}
      </section>

      {holdings.length > 0 && (
        <section aria-labelledby="compartilhada-valor" className={CARD}>
          <h2 id="compartilhada-valor" className="font-display text-lg font-semibold">
            Renda fixa e outros
          </h2>
          <ul className="divide-line flex flex-col divide-y">
            {holdings.map((h) => (
              <li
                key={h.id}
                className="flex items-baseline justify-between gap-3 py-3 first:pt-0 last:pb-0"
              >
                <p className="min-w-0 break-words">
                  {h.name}{" "}
                  <span className="text-muted text-sm">
                    {CLASS_LABEL[h.asset_class]}
                    {h.is_emergency_reserve ? " · reserva" : ""}
                    {h.as_of ? ` · saldo de ${formatDate(h.as_of)}` : ""}
                  </span>
                </p>
                <p className="font-semibold tabular-nums">{money(h.current_value)}</p>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section aria-labelledby="compartilhada-proventos" className={CARD}>
        <h2 id="compartilhada-proventos" className="font-display text-lg font-semibold">
          Proventos
        </h2>
        {months.length === 0 && latest.length === 0 ? (
          <p className="text-muted text-sm">Nenhum provento nesta moeda.</p>
        ) : (
          <>
            {hidden ? (
              <p className="text-muted text-sm">Gráfico escondido junto com os valores.</p>
            ) : (
              <ColumnChart
                heightClass="h-44"
                compare
                ariaLabel="Proventos recebidos por mês"
                footer={{ total: [0] }}
                series={[{ name: "Recebido", colorClass: "bg-series-1" }]}
                formatTick={(value) => formatCompactMoney(value, currency, hidden)}
                columns={months.map((m) => ({
                  key: m.month,
                  label: formatMonth(m.month),
                  title: formatMonthLong(m.month),
                  values: [toChartNumber(m.amount)],
                  texts: [money(m.amount)],
                }))}
              />
            )}
            {latest.length > 0 && (
              <div className="flex flex-col gap-2">
                <h3 className="font-semibold">Últimos recebidos</h3>
                <ul className="divide-line flex flex-col divide-y text-sm">
                  {latest.map((e) => (
                    <li key={e.id} className="flex items-baseline justify-between gap-3 py-2">
                      <span>
                        <span className="font-semibold">{e.ticker}</span>{" "}
                        <span className="text-muted">
                          {KIND_LABEL[e.kind]} · {formatDate(e.pay_date)}
                          {e.source === "auto" ? " · estimado" : ""}
                        </span>
                      </span>
                      <span className="tabular-nums">{money(e.amount)}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </>
        )}
      </section>
    </>
  );
}
