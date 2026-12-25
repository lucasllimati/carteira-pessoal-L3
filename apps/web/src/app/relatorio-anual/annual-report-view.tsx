"use client";

import { useCallback, useState } from "react";

import { SignedMoney } from "@/components/finance";
import { LoadError } from "@/components/load-error";
import { usePortfolio } from "@/components/portfolio-provider";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { whenFree } from "@/lib/when-free";
import { annualReport, reportYears, type AnnualReport } from "@/lib/annual-report";
import { formatDate, formatMoney, formatPercent } from "@/lib/format";
import { todayIso } from "@/lib/forms";
import { BTN_SECONDARY, TILE } from "@/components/ui";

import { AnnualFinanceSection } from "./annual-finance";

/** O servidor faz um relatório por pessoa: com outro no ar, espera a vez. */
const loadTax = () => whenFree(api.getMonthlyTax);

/**
 * Relatório anual do investidor (plano 2026-12-11, 8.2): o ano da carteira em uso numa
 * página para guardar e comparar. Valor a mercado no início e no fim do ano com a ponte
 * (início + dinheiro novo + resultado (preço + vendas) = fim), o ganho do ano com os proventos, a
 * rentabilidade contra o CDI,
 * compras e vendas, proventos por ativo e o DARF do ano. Tudo em reais; no fim, a
 * retrospectiva do dinheiro do dia a dia (Finanças, da pessoa, não da carteira);
 * "Imprimir ou salvar em PDF" como no Fechamento. Respeita "ocultar valores".
 */
export function AnnualReportView() {
  const { hidden, quotes, activePortfolio } = usePortfolio();
  const today = todayIso();
  const history = useResource(api.getHistory);
  const income = useResource(api.getIncome);
  const tax = useResource(loadTax);
  const loadValues = useCallback(
    () => whenFree(() => api.getValueHistory("BRL", null, quotes)),
    [quotes],
  );
  const values = useResource(loadValues);
  const loadReturns = useCallback(
    () => (quotes ? whenFree(() => api.getReturns("BRL", true, null)) : Promise.resolve(null)),
    [quotes],
  );
  const returns = useResource(loadReturns);
  const years = history.state.kind === "ready" ? reportYears(history.state.data, today) : [];
  const [chosen, setChosen] = useState<number | null>(null);
  // Abre no último ano fechado quando há um; senão, no ano de hoje.
  const year = chosen ?? years.find((y) => y < Number(today.slice(0, 4))) ?? years[0] ?? null;

  const required = [history, income, values];
  const failed = required.find((r) => r.state.kind === "error");
  const ready =
    history.state.kind === "ready" &&
    income.state.kind === "ready" &&
    values.state.kind === "ready" &&
    returns.state.kind !== "loading" &&
    tax.state.kind !== "loading";

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="sr-only">Relatório anual</h1>
          <p className="text-muted max-w-prose text-sm">
            O ano da carteira{activePortfolio ? ` "${activePortfolio.name}"` : ""} numa página para
            guardar e comparar: a bolsa e o dinheiro do dia a dia, em reais.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3 print:hidden">
          {years.length > 0 && year !== null && (
            <label className="flex items-center gap-2 text-sm">
              <span className="text-muted">Ano</span>
              <select
                value={year}
                onChange={(event) => setChosen(Number(event.target.value))}
                className="border-line bg-surface rounded-full border px-3 py-1.5"
              >
                {years.map((y) => (
                  <option key={y} value={y}>
                    {y}
                  </option>
                ))}
              </select>
            </label>
          )}
          <button type="button" onClick={() => window.print()} className={BTN_SECONDARY}>
            Imprimir ou salvar em PDF
          </button>
        </div>
        {year !== null && (
          <p className="hidden text-lg font-semibold print:block">
            Relatório de {year}
            {activePortfolio ? ` · ${activePortfolio.name}` : ""}
          </p>
        )}
      </div>

      {failed && failed.state.kind === "error" ? (
        <LoadError message={failed.state.message} onRetry={failed.reload} />
      ) : !ready || year === null ? (
        <div role="status" className="bg-surface h-48 animate-pulse rounded-2xl">
          <span className="sr-only">Montando o relatório…</span>
        </div>
      ) : (
        <Report
          report={annualReport({
            year,
            today,
            points: values.state.kind === "ready" ? values.state.data.points : [],
            history: history.state.kind === "ready" ? history.state.data : [],
            income: income.state.kind === "ready" ? income.state.data.events : [],
            tax: tax.state.kind === "ready" ? tax.state.data.months : [],
            returns:
              returns.state.kind === "ready" && returns.state.data ? returns.state.data.years : [],
          })}
          quotes={quotes}
          taxFailed={tax.state.kind === "error"}
          today={today}
          hidden={hidden}
        />
      )}
    </div>
  );
}

function Report({
  report,
  quotes,
  taxFailed,
  today,
  hidden,
}: {
  report: AnnualReport;
  quotes: boolean;
  taxFailed: boolean;
  today: string;
  hidden: boolean;
}) {
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  const { start, end, returns } = report;
  return (
    <>
      {report.partial && (
        <p className="bg-mist rounded-2xl p-3 text-sm">
          {report.year} ainda não acabou: os números vão só até hoje.
        </p>
      )}

      <section aria-labelledby="ano-valor" className="flex flex-col gap-3">
        <h2 id="ano-valor" className="font-display text-lg font-semibold">
          De onde a bolsa saiu e aonde chegou
        </h2>
        {end === null ? (
          <p className="text-muted text-sm">Sem investimentos na bolsa em {report.year}.</p>
        ) : (
          <>
            <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <div className={TILE}>
                <dt className="text-muted text-sm">No início do ano</dt>
                <dd className="text-xl font-semibold tabular-nums">
                  {start ? money(start.market) : money("0.00")}
                </dd>
                {start && <dd className="text-muted text-xs">em {formatDate(start.date)}</dd>}
              </div>
              <div className={TILE}>
                <dt className="text-muted text-sm">Dinheiro novo</dt>
                <dd className="text-xl font-semibold tabular-nums">
                  {report.newMoney === null ? "—" : money(report.newMoney)}
                </dd>
                <dd className="text-muted text-xs">compras − vendas</dd>
              </div>
              <div className={TILE}>
                <dt className="text-muted text-sm">Ganho com preço e vendas</dt>
                <dd className="text-xl">
                  {report.result === null ? (
                    "—"
                  ) : (
                    <SignedMoney
                      amount={report.result}
                      currency="BRL"
                      hidden={hidden}
                      gainLabel="ganho"
                      lossLabel="perda"
                    />
                  )}
                </dd>
                <dd className="text-muted text-xs">preço dos ativos e resultado das vendas</dd>
              </div>
              <div className={TILE}>
                <dt className="text-muted text-sm">{report.partial ? "Hoje" : "No fim do ano"}</dt>
                <dd className="text-xl font-semibold tabular-nums">{money(end.market)}</dd>
                <dd className="text-muted text-xs">
                  em {formatDate(end.date)} · aplicado {money(end.invested)}
                </dd>
              </div>
            </dl>
            {report.gain !== null && (
              <p className="bg-surface flex flex-wrap items-baseline gap-x-2 gap-y-1 rounded-2xl p-4">
                <span className="text-muted text-sm">Ganho no ano</span>
                <span className="text-xl">
                  <SignedMoney
                    amount={report.gain}
                    currency="BRL"
                    hidden={hidden}
                    gainLabel="ganho"
                    lossLabel="perda"
                  />
                </span>
                <span className="text-muted text-xs">
                  resultado (preço + vendas) + {money(report.income)} de proventos recebidos
                </span>
              </p>
            )}
            <p className="text-muted text-xs">
              {quotes
                ? "Valor de mercado pelos fechamentos de cada data."
                : "Sem as cotações ligadas, o valor de cada data é o custo: ligue as cotações para ver o valor de mercado."}{" "}
              Renda fixa, Tesouro e o que está em dólar não entram aqui.
            </p>
          </>
        )}
      </section>

      <section aria-labelledby="ano-rentabilidade" className="flex flex-col gap-3">
        <h2 id="ano-rentabilidade" className="font-display text-lg font-semibold">
          Rentabilidade
        </h2>
        {!quotes ? (
          <p className="text-muted text-sm">Ligue as cotações para ver a rentabilidade do ano.</p>
        ) : returns === null ? (
          <p className="text-muted text-sm">Sem rentabilidade para {report.year}.</p>
        ) : (
          <dl className="grid gap-3 sm:grid-cols-2">
            <div className={TILE}>
              <dt className="text-muted text-sm">Bolsa no ano</dt>
              <dd className="text-xl font-semibold tabular-nums">
                {formatPercent(returns.pct, hidden)}
              </dd>
              <dd className="text-muted text-xs">ponderada no tempo: aporte não conta</dd>
            </div>
            {returns.cdi !== null && (
              <div className={TILE}>
                <dt className="text-muted text-sm">CDI no ano</dt>
                <dd className="text-xl font-semibold tabular-nums">
                  {formatPercent(returns.cdi, hidden)}
                </dd>
                <dd className="text-muted text-xs">o que o dinheiro parado no CDI teria rendido</dd>
              </div>
            )}
          </dl>
        )}
      </section>

      <section aria-labelledby="ano-aportes" className="flex flex-col gap-3">
        <h2 id="ano-aportes" className="font-display text-lg font-semibold">
          Compras e vendas
        </h2>
        <dl className="grid gap-3 sm:grid-cols-2">
          <div className={TILE}>
            <dt className="text-muted text-sm">Comprou</dt>
            <dd className="text-xl font-semibold tabular-nums">{money(report.bought)}</dd>
          </div>
          <div className={TILE}>
            <dt className="text-muted text-sm">Vendeu</dt>
            <dd className="text-xl font-semibold tabular-nums">{money(report.sold)}</dd>
          </div>
        </dl>
      </section>

      <section aria-labelledby="ano-proventos" className="flex flex-col gap-3">
        <h2 id="ano-proventos" className="font-display text-lg font-semibold">
          Proventos recebidos: {money(report.income)}
        </h2>
        {report.incomeByTicker.length === 0 ? (
          <p className="text-muted text-sm">Nenhum provento recebido em {report.year}.</p>
        ) : (
          <ol className="bg-surface divide-line divide-y rounded-2xl text-sm">
            {report.incomeByTicker.map((item) => (
              <li key={item.ticker} className="flex justify-between gap-3 px-4 py-2.5">
                <span className="font-semibold">{item.ticker}</span>
                <span className="tabular-nums">{money(item.amount)}</span>
              </li>
            ))}
          </ol>
        )}
      </section>

      <section aria-labelledby="ano-imposto" className="flex flex-col gap-3">
        <h2 id="ano-imposto" className="font-display text-lg font-semibold">
          Imposto de renda
        </h2>
        {taxFailed ? (
          <p className="text-muted text-sm">
            Não foi possível montar o imposto agora. Veja em Imposto de renda.
          </p>
        ) : report.darfMonths === 0 ? (
          <p className="text-muted text-sm">Nenhum DARF da bolsa em {report.year}.</p>
        ) : (
          <dl className="grid gap-3 sm:grid-cols-2">
            <div className={TILE}>
              <dt className="text-muted text-sm">DARF do ano</dt>
              <dd className="text-xl font-semibold tabular-nums">{money(report.darf)}</dd>
              <dd className="text-muted text-xs">
                {report.darfMonths} {report.darfMonths === 1 ? "mês" : "meses"} com imposto
              </dd>
              {report.darfUncertain && (
                <dd className="text-warn-ink text-xs font-semibold">
                  A conferir: falta o custo de alguma venda. Veja em Imposto de renda.
                </dd>
              )}
            </div>
            <div className={TILE}>
              <dt className="text-muted text-sm">Pago (informado)</dt>
              <dd className="text-xl font-semibold tabular-nums">{money(report.darfPaid)}</dd>
            </div>
          </dl>
        )}
        <p className="text-muted text-xs">
          O imposto é sempre o da carteira principal, apurado mês a mês.
        </p>
      </section>

      <AnnualFinanceSection year={report.year} today={today} hidden={hidden} />
    </>
  );
}
