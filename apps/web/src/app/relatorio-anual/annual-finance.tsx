"use client";

import Link from "next/link";
import { useCallback } from "react";

import { ColumnChart } from "@/components/charts/column-chart";
import { StatRow } from "@/components/charts/stat-row";
import { SignedMoney } from "@/components/finance";
import { SpendingChanges } from "@/components/spending-changes";
import { LoadError } from "@/components/load-error";
import { TILE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { annualFinance, type AnnualFinance } from "@/lib/annual-finance";
import {
  formatCompactMoney,
  formatMoney,
  formatMonth,
  formatMonthLong,
  formatShare,
  toChartNumber,
} from "@/lib/format";
import { todayIso } from "@/lib/forms";
import { formatRate } from "@/lib/insights";
import { categoryChanges } from "@/lib/month-close";
import { count } from "@/lib/plural";
import { subcategoryLine, topSubcategories } from "@/lib/subcategory-spending";

/**
 * Retrospectiva do ano em Finanças, no fim do Relatório anual: quanto entrou, quanto saiu
 * e quanto sobrou no ano, mês a mês, os meses de destaque e para onde o dinheiro foi.
 * Em reais, sem endpoint novo (ver `lib/annual-finance.ts`). Carrega à parte da bolsa: se
 * Finanças falhar, o resto do relatório continua. Respeita "ocultar valores".
 */
export function AnnualFinanceSection({
  year,
  today,
  hidden,
}: {
  year: number;
  today: string;
  hidden: boolean;
}) {
  const ended = year < Number(today.slice(0, 4));
  const load = useCallback(async () => {
    const [next, previous, history, categories, before, details, subcategories] = await Promise.all(
      [
        // `closed` do resumo de janeiro do ano seguinte = os 12 meses do ano.
        api.getFinanceSummary(`${year + 1}-01`),
        // O ano anterior só serve de comparação em ano encerrado; se falhar, segue sem ele.
        ended ? api.getFinanceSummary(`${year}-01`).catch(() => null) : Promise.resolve(null),
        api.getSpendingHistory(`${year}-12`),
        api.listFinanceCategories(),
        // Extras: se falharem, o relatório segue sem eles.
        ended ? api.getSpendingHistory(`${year - 1}-12`).catch(() => null) : Promise.resolve(null),
        api.getSubcategorySpending(`${year}-12`, `${year}-01`).catch(() => []),
        api.listSubcategories().catch(() => []),
      ],
    );
    return { next, previous, history, categories, before, details, subcategories };
  }, [year, ended]);
  const resource = useResource(load);

  return (
    <section aria-labelledby="ano-financas" className="flex flex-col gap-3">
      <h2 id="ano-financas" className="font-display text-lg font-semibold">
        Dinheiro do dia a dia
      </h2>
      {resource.state.kind === "loading" && (
        <div role="status" className="bg-surface h-48 animate-pulse rounded-2xl">
          <span className="sr-only">Montando a retrospectiva de Finanças…</span>
        </div>
      )}
      {resource.state.kind === "error" && (
        <LoadError message={resource.state.message} onRetry={resource.reload} />
      )}
      {resource.state.kind === "ready" && (
        <AnnualFinanceBody
          year={year}
          hidden={hidden}
          subs={topSubcategories(resource.state.data.details, resource.state.data.subcategories)}
          before={resource.state.data.before?.rows ?? []}
          rows={resource.state.data.history.rows}
          names={new Map(resource.state.data.categories.map((c) => [c.id, c.name]))}
          report={annualFinance({
            year,
            today,
            flows: resource.state.data.next.closed,
            previousFlows: resource.state.data.previous?.closed ?? null,
            categories: resource.state.data.history.rows,
          })}
        />
      )}
    </section>
  );
}

type Spent = { category_id: string | null; total: string }[];

export function AnnualFinanceBody({
  year,
  report,
  names,
  hidden,
  subs = new Map(),
  rows = [],
  before: lastYear = [],
}: {
  year: number;
  report: AnnualFinance | null;
  /** As maiores subcategorias de cada categoria. */
  subs?: ReturnType<typeof topSubcategories>;
  /** O gasto por categoria do ano e do anterior (vazio = não compara). */
  rows?: Spent;
  before?: Spent;
  names: Map<string, string>;
  hidden: boolean;
}) {
  if (report === null) {
    return (
      <p className="text-muted text-sm">
        Sem lançamentos em reais em Finanças em {year}.{" "}
        <Link href="/financas" className="text-brand font-medium hover:underline">
          Abrir Finanças
        </Link>
      </p>
    );
  }
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  const { previous } = report;
  const label = (id: string | null) =>
    id === null ? "Sem categoria" : (names.get(id) ?? "Categoria");
  const bars = (list: Spent) =>
    list.map((r) => ({
      key: r.category_id ?? "none",
      label: label(r.category_id),
      total: r.total,
    }));
  const changes =
    lastYear.length === 0 ? [] : categoryChanges(bars(rows), bars(lastYear)).slice(0, 5);
  const before = (value: string) => (previous ? `em ${previous.year}: ${money(value)}` : undefined);
  return (
    <>
      <p className="text-muted text-xs">
        {report.partial ? `${year} ainda não acabou: os números vão só até hoje. ` : ""}
        Só em reais. Transferências entre as suas contas e o gasto &quot;Para terceiros&quot; não
        contam. Finanças é da pessoa: vale para qualquer carteira.
      </p>

      <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <div className={TILE}>
          <dt className="text-muted text-sm">Entrou</dt>
          <dd className="text-xl font-semibold tabular-nums">{money(report.income)}</dd>
          {previous && <dd className="text-muted text-xs">{before(previous.income)}</dd>}
        </div>
        <div className={TILE}>
          <dt className="text-muted text-sm">Saiu</dt>
          <dd className="text-xl font-semibold tabular-nums">{money(report.expense)}</dd>
          {previous && <dd className="text-muted text-xs">{before(previous.expense)}</dd>}
        </div>
        <div className={TILE}>
          <dt className="text-muted text-sm">Sobrou</dt>
          <dd className="text-xl">
            <SignedMoney
              amount={report.saved}
              currency="BRL"
              hidden={hidden}
              gainLabel="sobrou"
              lossLabel="faltou"
            />
          </dd>
          {previous && <dd className="text-muted text-xs">{before(previous.saved)}</dd>}
        </div>
        <div className={TILE}>
          <dt className="text-muted text-sm">Taxa de poupança</dt>
          <dd className="text-xl font-semibold tabular-nums">
            {report.rate === null ? "—" : formatRate(report.rate, hidden)}
          </dd>
          <dd className="text-muted text-xs">
            {report.rate === null ? "sem receita no ano" : "do que entrou, sobrou"}
          </dd>
        </div>
      </dl>

      {!hidden && report.closedActive > 0 && (
        <StatRow
          stats={[
            {
              label: "Mês mais caro",
              value: report.priciest ? formatMonthLong(report.priciest.month) : "—",
              note: report.priciest ? `gastou ${money(report.priciest.amount)}` : undefined,
            },
            {
              label: "Mês mais leve",
              value: report.lightest ? formatMonthLong(report.lightest.month) : "—",
              note: report.lightest ? `gastou ${money(report.lightest.amount)}` : undefined,
            },
            {
              label: "Meses no azul",
              value: `${report.blueMonths} de ${report.closedActive}`,
              note: "entrou mais do que saiu",
            },
            {
              label: "Gasto médio por mês",
              value: report.averageExpense ? money(report.averageExpense) : "—",
              note: `${count(report.closedActive, "mês fechado", "meses fechados")} com movimento`,
            },
          ]}
        />
      )}

      <div className="bg-surface flex flex-col gap-2 rounded-2xl p-4 sm:p-5">
        <h3 className="font-semibold">Mês a mês</h3>
        <p className="text-muted text-sm">Receitas acima da linha, gastos abaixo.</p>
        <ColumnChart
          hidden={hidden}
          extraNames={["Sobrou"]}
          // A média é só dos meses fechados com movimento, como no "Gasto médio por mês".
          footer={{
            total: [0, 1, 2],
            mean: [0, 1, 2],
            counts: (c) => c.values.some((value) => value > 0) && c.key < todayIso().slice(0, 7),
          }}
          ariaLabel={`Receitas e gastos de cada mês de ${year}, em reais`}
          diverging
          heightClass="h-48"
          series={[
            { name: "Receitas", colorClass: "bg-series-1" },
            { name: "Gastos", colorClass: "bg-series-2" },
          ]}
          formatTick={(value) => formatCompactMoney(value, "BRL", hidden)}
          columns={report.months.map((m) => ({
            key: m.month,
            label: formatMonth(m.month),
            title: formatMonthLong(m.month),
            values: [toChartNumber(m.income), Math.max(0, toChartNumber(m.expense))],
            texts: [money(m.income), money(m.expense)],
            extras: [money(m.net)],
          }))}
        />
      </div>

      <div className="flex flex-col gap-2">
        <h3 className="font-semibold">Para onde foi o dinheiro</h3>
        {report.topCategories.length === 0 ? (
          <p className="text-muted text-sm">Nenhum gasto por categoria em {year}.</p>
        ) : (
          <ol className="bg-surface divide-line divide-y rounded-2xl text-sm">
            {report.topCategories.map((item) => (
              <li key={item.categoryId ?? "sem"} className="flex flex-col gap-1.5 px-4 py-2.5">
                <div className="flex justify-between gap-3">
                  <span className="font-semibold">{label(item.categoryId)}</span>
                  <span className="tabular-nums">
                    {money(item.total)}{" "}
                    <span className="text-muted">({formatShare(item.share, hidden)})</span>
                  </span>
                </div>
                {item.categoryId !== null && subs.has(item.categoryId) && (
                  <p className="text-muted">{subcategoryLine(subs.get(item.categoryId), money)}</p>
                )}
                {!hidden && (
                  <div aria-hidden="true" className="bg-mist h-1.5 overflow-hidden rounded-full">
                    <div
                      className="bg-series-2 h-full rounded-full"
                      style={{ width: `${Math.min(100, Number(item.share))}%` }}
                    />
                  </div>
                )}
              </li>
            ))}
          </ol>
        )}
        <p className="text-muted text-xs">
          Fatia sobre o gasto das categorias do ano. Receita não entra aqui.
        </p>
      </div>

      {changes.length > 0 && (
        <div className="flex flex-col gap-2">
          <h3 className="font-semibold">O que mudou desde {year - 1}</h3>
          <SpendingChanges changes={changes} hidden={hidden} />
        </div>
      )}
    </>
  );
}
