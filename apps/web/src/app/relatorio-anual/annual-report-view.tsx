"use client";

import { useCallback, useMemo, useState } from "react";

import { IncomeByTicker } from "@/components/income-by-ticker";
import { ALL_CLASSES, ClassFilter } from "@/components/class-filter";
import { SignedMoney } from "@/components/finance";
import { LoadError } from "@/components/load-error";
import { usePortfolio } from "@/components/portfolio-provider";
import { useResource } from "@/components/use-resource";
import { BridgeChart } from "@/components/charts/bridge-chart";
import { TableDownload } from "@/components/table-download";
import { ANNUAL_COLUMNS, annualLines } from "@/lib/screen-tables";
import * as api from "@/lib/api";
import { whenFree } from "@/lib/when-free";
import { annualReport, reportYears, type AnnualReport } from "@/lib/annual-report";
import { subtractMoney } from "@/lib/decimal";
import { moreOrLess } from "@/lib/month-average";
import { classKey, classNameOf, heldClasses } from "@/lib/class-key";
import { formatDate, formatMoney, formatPercent } from "@/lib/format";
import { todayIso } from "@/lib/forms";
import { BTN_SECONDARY, TILE } from "@/components/ui";

import { AnnualFinanceSection } from "./annual-finance";
import { NetWorthSection } from "./net-worth-section";

/** O servidor faz um relatório por pessoa: com outro no ar, espera a vez. */
const loadTax = () => whenFree(api.getMonthlyTax);
/** A classe de cada ativo em reais, inclusive a do que já foi vendido. */
const loadClasses = () => whenFree(() => api.getContributions("BRL", null, false));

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
  const { data, hidden, quotes, activePortfolio } = usePortfolio();
  const today = todayIso();
  const known = useResource(loadClasses);
  const assets = known.state.kind === "ready" ? known.state.data.assets : null;
  const classes = useMemo(
    () =>
      heldClasses(
        (assets ?? []).map((a) => ({ ...a, currency: "BRL" as const })),
        data?.custom_classes,
      ),
    [assets, data?.custom_classes],
  );
  const [chosenClass, setChosenClass] = useState<string | null>(null);
  const assetClass = useMemo(
    () => classes.find((c) => classKey(c) === chosenClass) ?? null,
    [classes, chosenClass],
  );
  const tickers =
    assetClass && assets
      ? new Set(assets.filter((a) => classKey(a) === classKey(assetClass)).map((a) => a.ticker))
      : null;
  const loadHistory = useCallback(() => api.getHistory(assetClass), [assetClass]);
  const history = useResource(loadHistory);
  const income = useResource(api.getIncome);
  const tax = useResource(loadTax);
  const loadValues = useCallback(
    () => whenFree(() => api.getValueHistory("BRL", assetClass, quotes)),
    [quotes, assetClass],
  );
  const values = useResource(loadValues);
  const loadReturns = useCallback(
    () =>
      quotes
        ? whenFree(() => api.getReturns("BRL", true, null, false, false, null, assetClass))
        : Promise.resolve(null),
    [quotes, assetClass],
  );
  const returns = useResource(loadReturns);
  // Também os anos em que só havia conta ou renda fixa.
  const wealth = useResource(api.getNetWorthHistory);
  const wealthPoints = wealth.state.kind === "ready" ? wealth.state.data : [];
  const years =
    history.state.kind === "ready"
      ? reportYears([...history.state.data, ...wealthPoints], today)
      : [];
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
    wealth.state.kind !== "loading" &&
    tax.state.kind !== "loading";

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="sr-only">Relatório anual</h1>
          <p className="text-muted text-sm">
            O ano da carteira em uso numa página para guardar e comparar: a bolsa e o dinheiro do
            dia a dia, em reais.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3 print:hidden">
          {/* Guardam o lugar dos filtros, que chegam depois e empurrariam a página. */}
          {known.state.kind === "loading" && (
            <span aria-hidden="true" className="bg-surface h-9 w-32 animate-pulse rounded-full" />
          )}
          <ClassFilter
            classes={classes}
            value={assetClass && classKey(assetClass)}
            onChange={(next) => setChosenClass(next === ALL_CLASSES ? null : next)}
          />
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
          {!ready && years.length === 0 && (
            <span aria-hidden="true" className="bg-surface h-9 w-28 animate-pulse rounded-full" />
          )}
          <button type="button" onClick={() => window.print()} className={BTN_SECONDARY}>
            Imprimir ou salvar em PDF
          </button>
        </div>
        {year !== null && (
          <p className="hidden text-lg font-semibold print:block">
            Relatório de {year}
            {activePortfolio ? ` · ${activePortfolio.name}` : ""}
            {assetClass ? ` · só ${classNameOf(assetClass)}` : ""}
          </p>
        )}
      </div>

      {failed && failed.state.kind === "error" ? (
        <LoadError message={failed.state.message} onRetry={failed.reload} />
      ) : !ready || year === null ? (
        <div role="status" className="bg-surface h-dvh animate-pulse rounded-2xl">
          <span className="sr-only">Montando o relatório…</span>
        </div>
      ) : (
        <Report
          report={annualReport({
            year,
            today,
            points: values.state.kind === "ready" ? values.state.data.points : [],
            history: history.state.kind === "ready" ? history.state.data : [],
            income: (income.state.kind === "ready" ? income.state.data.events : []).filter(
              (event) => tickers === null || tickers.has(event.ticker),
            ),
            tax: tax.state.kind === "ready" ? tax.state.data.months : [],
            returns:
              returns.state.kind === "ready" && returns.state.data ? returns.state.data.years : [],
          })}
          quotes={quotes}
          className={assetClass && classNameOf(assetClass)}
          taxFailed={tax.state.kind === "error"}
          today={today}
          hidden={hidden}
          wealth={wealth}
        />
      )}
    </div>
  );
}

function Report({
  report,
  quotes,
  className,
  taxFailed,
  today,
  hidden,
  wealth,
}: {
  wealth: Parameters<typeof NetWorthSection>[0]["wealth"];
  report: AnnualReport;
  quotes: boolean;
  /** Só uma classe: sai o que é da pessoa inteira (imposto e Finanças). */
  className: string | null;
  taxFailed: boolean;
  today: string;
  hidden: boolean;
}) {
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  const incomeChange =
    report.incomeBefore === null
      ? null
      : moreOrLess(subtractMoney(report.income, report.incomeBefore), money);
  const { start, end, returns } = report;
  return (
    <>
      <div className="flex sm:-mb-3 sm:justify-end print:hidden">
        <TableDownload
          hidden={hidden}
          screen={`relatorio-${report.year}`}
          what={`o relatório de ${report.year}`}
          columns={ANNUAL_COLUMNS}
          rows={annualLines(report, className !== null)}
        />
      </div>
      {report.partial && (
        <p className="bg-mist rounded-2xl p-3 text-sm">
          {report.year} ainda não acabou: os números vão só até hoje.
        </p>
      )}

      {className === null && (
        <NetWorthSection wealth={wealth} year={report.year} today={today} hidden={hidden} />
      )}

      <section aria-labelledby="ano-valor" className="flex flex-col gap-3">
        <h2 id="ano-valor" className="font-display text-lg font-semibold">
          {className === null
            ? "De onde a bolsa saiu e aonde chegou"
            : `${className}: de onde saiu e aonde chegou`}
        </h2>
        {end === null ? (
          <p className="text-muted text-sm">
            Sem {className ?? "investimentos na bolsa"} em {report.year}.
          </p>
        ) : (
          <>
            <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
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
            {!hidden && report.newMoney !== null && report.result !== null && (
              <div className="bg-surface rounded-2xl p-4 sm:p-5">
                <BridgeChart
                  ariaLabel="Do início ao fim do ano: o que somou e o que tirou"
                  steps={[
                    {
                      label: "No início do ano",
                      amount: start?.market ?? "0.00",
                      text: money(start?.market ?? "0.00"),
                      kind: "total",
                    },
                    {
                      label: "Dinheiro novo",
                      amount: report.newMoney,
                      text: money(report.newMoney),
                      kind: "change",
                    },
                    {
                      label: "Preço e vendas",
                      amount: report.result,
                      text: money(report.result),
                      kind: "change",
                    },
                    {
                      label: report.partial ? "Hoje" : "No fim do ano",
                      amount: end.market,
                      text: money(end.market),
                      kind: "total",
                    },
                  ]}
                />
              </div>
            )}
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
          <dl className="grid grid-cols-2 gap-3">
            <div className={TILE}>
              <dt className="text-muted text-sm">{className ?? "Bolsa"} no ano</dt>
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
        <dl className="grid grid-cols-2 gap-3">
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
        {(report.incomeBefore !== null || (report.incomeByMonth && report.income !== "0.00")) && (
          <p className="text-muted text-sm">
            {report.incomeByMonth !== null && `Média de ${money(report.incomeByMonth)} por mês. `}
            {report.incomeBefore !== null &&
              `Em ${report.year - 1}${report.partial ? ", até o mesmo dia" : ""}: ${money(report.incomeBefore)}${
                incomeChange ? ` (${incomeChange} agora)` : ""
              }.`}
          </p>
        )}
        {report.incomeByTicker.length === 0 ? (
          <p className="text-muted text-sm">Nenhum provento recebido em {report.year}.</p>
        ) : (
          <IncomeByTicker items={report.incomeByTicker} money={money} />
        )}
      </section>

      {className === null ? (
        <>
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
              <dl className="grid grid-cols-2 gap-3">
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
      ) : (
        <p className="text-muted text-xs">
          O imposto de renda e o dinheiro do dia a dia são da pessoa inteira: escolha todas as
          classes para ver.
        </p>
      )}
    </>
  );
}
