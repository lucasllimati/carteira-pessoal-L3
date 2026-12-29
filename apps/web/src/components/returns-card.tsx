"use client";

import { useCallback, useState } from "react";

import { IndexChart, type IndexSeries } from "@/components/charts/index-chart";
import { StatRow } from "@/components/charts/stat-row";
import { HowItWorks } from "@/components/how-it-works";
import { LoadError } from "@/components/load-error";
import { usePortfolio } from "@/components/portfolio-provider";
import { useResource } from "@/components/use-resource";
import { TableDownload } from "@/components/table-download";
import { RETURN_COLUMNS } from "@/lib/screen-tables";
import * as api from "@/lib/api";
import { type Classed, classKey, classNameOf } from "@/lib/class-key";
import { returnStats } from "@/lib/chart-stats";
import {
  formatDate,
  formatMonth,
  formatMonthLong,
  formatPercent,
  isNegative,
  toChartNumber,
  type CurrencyCode,
} from "@/lib/format";
import { todayIso } from "@/lib/forms";
import {
  PERIOD_LABEL,
  annualized,
  assetKey,
  indexPct,
  monthGrid,
  periodStart,
  shareOfCdi,
  type ReturnsPeriod,
  formatPoints,
  yearComparisons,
  type YearComparison,
  type YearRow,
} from "@/lib/returns";
import { blend, type Mix, MIX_KEY, type MixKey, mixText, readMix } from "@/lib/reference-mix";
import { readOwn, writeOwn } from "@/lib/person-store";
import { whenFree } from "@/lib/when-free";
import { CompareAssets } from "./compare-assets-form";
import { ReferenceMixForm } from "./reference-mix-form";
import { CARD } from "./ui";
import { Segmented } from "./segmented";

// Cor fixa por série (skill dataviz): a carteira no verde da marca, os índices na
// paleta categórica validada. Selic e IFIX usam o tom escuro (claro, no tema escuro) do
// índice mais próximo, CDI e IPCA: os dois verdes que sobram se confundem com a carteira.
const SERIES: { key: api.ReturnsBenchmark; name: string; color: string }[] = [
  { key: "portfolio", name: "Minha carteira", color: "var(--series-1)" },
  { key: "cdi", name: "CDI", color: "var(--cat-1)" },
  { key: "selic", name: "Selic", color: "color-mix(in oklab, var(--cat-1) 45%, var(--ink))" },
  { key: "ipca", name: "IPCA", color: "var(--cat-2)" },
  { key: "ibovespa", name: "Ibovespa", color: "var(--cat-6)" },
  { key: "ifix", name: "IFIX", color: "color-mix(in oklab, var(--cat-2) 50%, var(--ink))" },
  { key: "dollar", name: "Dólar", color: "var(--cat-4)" },
  { key: "sp500", name: "S&P 500", color: "var(--cat-5)" },
];

// Neutra: o verde da paleta se confunde com o da carteira.
const MIX_COLOR = "var(--muted)";

// Os ativos escolhidos usam o tom misturado com a tinta das cores do exterior e do Ibovespa.
const ASSET_COLORS = ["--cat-6", "--cat-5", "--cat-4"].map(
  (color) => `color-mix(in oklab, var(${color}) 50%, var(--ink))`,
);

// Muitas linhas juntas embaralham o gráfico: o exterior entra quando a pessoa pede.
const FIRST_SHOWN: Record<CurrencyCode, api.ReturnsBenchmark[]> = {
  BRL: ["cdi", "ipca", "ibovespa"],
  USD: ["sp500"],
};

// Um fundo imobiliário se compara com o índice dos fundos, não com o das ações.
const FIRST_SHOWN_FUND: api.ReturnsBenchmark[] = ["cdi", "ifix"];

const MONTHS = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"];

/**
 * Rentabilidade ponderada no tempo (ADR 0015): a carteira contra os índices escolhidos
 * (CDI, Selic, IPCA, Ibovespa, IFIX, dólar e S&P 500; em dólar, o S&P 500) em
 * base 100 no período escolhido, os totais, a maior queda e a tabela ano × mês (verde
 * quando sobe, vermelho quando cai, sempre com o número e o sinal). Precisa das cotações
 * (sem elas o valor de cada dia seria o custo). Oculto, somem o gráfico e os números.
 * Em reais, quem tem dólar escolhe entre só os reais e a carteira inteira (o dólar pela
 * PTAX de venda de cada dia, ADR 0019); começa na carteira inteira. A série principal é a
 * "Minha carteira"; com "Bolsa + renda fixa", soma os investimentos acompanhados pelo valor (fora a
 * reserva), que rendem no dia do saldo informado.
 *
 * Com `ticker` (tela do ativo), a série principal é só esse ativo, na moeda dele, contra os
 * mesmos índices; as escolhas de reais + dólar e de renda fixa não se aplicam e somem.
 */
export function ReturnsCard({
  currency,
  combined = false,
  onOnlyReais,
  ticker = null,
  assetClass = null,
}: {
  currency: CurrencyCode;
  /** "Tudo": a bolsa inteira em reais, com o dólar pela PTAX de cada dia (ADR 0019). */
  combined?: boolean;
  /** Troca o filtro da tela para Reais (quando falta a cotação do dólar de algum dia). */
  onOnlyReais?: () => void;
  ticker?: string | null;
  /**
   * Na Análise, só essa classe, contra os mesmos índices. Na tela do ativo, a classe dele. Um
   * fundo imobiliário começa contra o IFIX.
   */
  assetClass?: Classed | null;
}) {
  const { quotes, hidden } = usePortfolio();
  const [period, setPeriod] = useState<ReturnsPeriod>("12m");
  const [fixedIncome, setFixedIncome] = useState(false);
  const [picked, setPicked] = useState<Partial<Record<CurrencyCode, api.ReturnsBenchmark[]>>>({});
  const [assets, setAssets] = useState<string[]>([]);
  const fund = assetClass?.asset_class === "fiis";
  const only = ticker === null ? assetClass : null;
  // Textos, e não o objeto: a tela monta outro a cada render, e a série seria pedida de novo.
  const base = only?.asset_class ?? null;
  const customId = only?.custom_class?.id ?? null;
  const compared = picked[currency] ?? (fund ? FIRST_SHOWN_FUND : FIRST_SHOWN[currency]);
  const compare = (key: api.ReturnsBenchmark) =>
    setPicked({
      ...picked,
      [currency]: compared.includes(key) ? compared.filter((k) => k !== key) : [...compared, key],
    });
  const since = periodStart(period, todayIso());
  const load = useCallback(
    () =>
      whenFree(() =>
        api.getReturns(
          currency,
          quotes,
          since,
          combined,
          fixedIncome && !ticker && !base,
          ticker,
          base && { asset_class: base, custom_class: customId === null ? null : { id: customId } },
          assets,
        ),
      ),
    [currency, quotes, since, combined, fixedIncome, ticker, base, customId, assets],
  );

  return (
    <section aria-labelledby="rentabilidade" className={CARD}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id="rentabilidade" className="font-display text-lg font-semibold">
            Rentabilidade
          </h2>
          <p className="text-muted text-sm">
            {ticker
              ? `Só ${ticker}, desde a primeira compra dentro do período.`
              : only
                ? `Só ${classNameOf(only)}, contra os índices.`
                : fixedIncome
                  ? "A bolsa com a renda fixa, contra os índices."
                  : "A linha Minha carteira é só o que você tem na bolsa, contra os índices."}
          </p>
        </div>
        {ticker === null && only === null && (
          <Segmented
            label="O que a rentabilidade soma"
            value={fixedIncome ? "both" : "stocks"}
            onChange={(next) => setFixedIncome(next === "both")}
            options={[
              { value: "stocks", label: "Só a bolsa" },
              { value: "both", label: "Bolsa + renda fixa" },
            ]}
          />
        )}
        <Segmented
          label="Período da rentabilidade"
          value={period}
          onChange={setPeriod}
          options={(Object.keys(PERIOD_LABEL) as ReturnsPeriod[]).map((value) => ({
            value,
            label: PERIOD_LABEL[value],
          }))}
        />
      </div>
      {quotes && <CompareAssets codes={assets} onChange={setAssets} />}
      {quotes ? (
        <ReturnsBody
          key={`${currency}-${since}-${combined}-${fixedIncome}-${ticker}-${only && classKey(only)}-${assets.join()}`}
          load={load}
          mainName={ticker ?? (only && classNameOf(only))}
          hidden={hidden}
          compared={compared}
          onCompare={compare}
          onOnlyReais={onOnlyReais}
        />
      ) : (
        <p className="text-muted text-sm">
          Ligue as cotações para ver a rentabilidade: sem elas, o valor de cada dia seria o custo, e
          só os proventos e as vendas acima do custo apareceriam como ganho.
        </p>
      )}
      <HowItWorks>
        {ticker === null &&
          only === null &&
          (fixedIncome
            ? "Entram a bolsa (ações, FIIs, ETFs e BDRs), a renda fixa, o Tesouro e os outros investimentos acompanhados pelo valor, fora a reserva de emergência; o rendimento deles entra no dia do saldo informado. "
            : "Entram ações, FIIs, ETFs e BDRs: renda fixa, Tesouro e outros investimentos pelo valor ficam de fora. ")}
        Ponderada no tempo: aportes e vendas não contam como ganho; proventos contam.
        {currency === "BRL"
          ? " Comparada com índices nos mesmos dias; o S&P 500 aparece convertido em reais."
          : " Comparada com o S&P 500 nos mesmos dias."}{" "}
        Os ativos que você acrescenta contam com os proventos brutos reinvestidos, na mesma moeda do
        gráfico, até o último fechamento.
        {combined &&
          " Em Tudo, a parte em dólar entra pela PTAX de venda de cada dia, e a alta ou a queda do dólar conta como rentabilidade."}
      </HowItWorks>
    </section>
  );
}

function ReturnsBody({
  load,
  mainName,
  hidden,
  compared,
  onCompare,
  onOnlyReais,
}: {
  load: () => Promise<api.PortfolioReturns>;
  /** Nome da série principal no lugar de "Minha carteira": o código do ativo ou a classe filtrada. */
  mainName: string | null;
  hidden: boolean;
  compared: api.ReturnsBenchmark[];
  onCompare: (key: api.ReturnsBenchmark) => void;
  onOnlyReais?: () => void;
}) {
  const returns = useResource(load);
  // O corpo só monta no navegador, com a pessoa já dentro.
  const { session } = usePortfolio();
  const email = session.kind === "signed-in" ? session.account.email : null;
  const [mix, setMix] = useState<Mix | null>(() =>
    email === null || mainName ? null : readMix(readOwn(MIX_KEY, email)),
  );
  const saveMix = (next: Mix | null) => {
    if (email !== null) writeOwn(MIX_KEY, email, next && JSON.stringify(next));
    setMix(next);
  };
  if (returns.state.kind === "loading") {
    return (
      <div role="status" className="bg-mist h-64 animate-pulse rounded-xl">
        <span className="sr-only">Montando a rentabilidade…</span>
      </div>
    );
  }
  if (returns.state.kind === "error") {
    return <LoadError message={returns.state.message} onRetry={returns.reload} />;
  }
  const data = returns.state.data;
  if (data.fx_missing) {
    return (
      <div role="status" className="flex flex-col items-start gap-3 text-sm">
        <p className="text-muted">
          Faltou a cotação do dólar (PTAX do Banco Central) em algum dia, e a soma de reais + dólar
          não sai sem ela. Tente de novo em instantes ou veja só a parte em reais.
        </p>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={returns.reload}
            className="border-line hover:text-ink focus-visible:outline-brand rounded-full border px-3 py-1 focus-visible:outline-2"
          >
            Tentar de novo
          </button>
          {onOnlyReais && (
            <button
              type="button"
              onClick={onOnlyReais}
              className="border-line hover:text-ink focus-visible:outline-brand rounded-full border px-3 py-1 focus-visible:outline-2"
            >
              Ver só em reais
            </button>
          )}
        </div>
      </div>
    );
  }
  if (data.points.length === 0) {
    return <p className="text-muted text-sm">Ainda sem histórico neste período.</p>;
  }
  const available = SERIES.filter(
    (s) => data.totals[s.key] !== null && data.totals[s.key] !== undefined,
  ).map((s) =>
    s.key !== "portfolio"
      ? s
      : mainName
        ? { ...s, name: mainName }
        : data.with_holdings
          ? { ...s, name: "Minha carteira + renda fixa" }
          : s,
  );
  const shown = available.filter((s) => s.key === "portfolio" || compared.includes(s.key));
  const portfolioPct = data.totals.portfolio ?? null;
  const yearly = annualized(
    portfolioPct,
    data.points[0].date,
    data.points[data.points.length - 1].date,
  );
  const ofCdi = shareOfCdi(portfolioPct, data.totals.cdi ?? null);
  const series: IndexSeries[] = shown.map((s) => ({
    key: s.key,
    name: s.name,
    color: s.color,
    main: s.key === "portfolio",
    values: data.points.map((p) => (p[s.key] === null ? null : toChartNumber(p[s.key] as string))),
    texts: data.points.map((p) =>
      p[s.key] === null ? "—" : formatPercent(indexPct(p[s.key] as string), hidden),
    ),
  }));
  // Os ativos escolhidos, com a cor pela ordem da escolha.
  const chosen = data.assets.map((asset, i) => ({
    asset,
    key: assetKey(asset.code),
    name: asset.code,
    color: ASSET_COLORS[i % ASSET_COLORS.length],
  }));
  const drawn = chosen.filter((c) => c.asset.total !== null);
  const failed = chosen.filter((c) => c.asset.total === null).map((c) => c.name);
  for (const { asset, key, name, color } of drawn) {
    series.push({
      key,
      name,
      color,
      values: asset.values.map((value) => (value === null ? null : toChartNumber(value))),
      texts: asset.values.map((value) =>
        value === null ? "—" : formatPercent(indexPct(value), hidden),
      ),
    });
  }
  const indexes = available.map((s) => s.key).filter((key): key is MixKey => key !== "portfolio");
  // Um índice da mistura sem dado neste período: a mistura some, em vez de sair errada.
  const usable = mix && Object.keys(mix).every((key) => indexes.includes(key as MixKey));
  const blended = usable ? blend(data.points, mix) : [];
  const mixIndex = blended.at(-1) ?? null;
  if (mixIndex !== null) {
    series.push({
      key: "mix",
      name: "Minha mistura",
      color: MIX_COLOR,
      values: blended.map((value) => (value === null ? null : toChartNumber(value))),
      texts: blended.map((value) =>
        value === null ? "—" : formatPercent(indexPct(value), hidden),
      ),
    });
  }

  return (
    <>
      <div role="group" aria-label="Comparar com" className="flex flex-wrap gap-2 text-sm">
        {available
          .filter((s) => s.key !== "portfolio")
          .map((s) => (
            <button
              key={s.key}
              type="button"
              aria-pressed={compared.includes(s.key)}
              onClick={() => onCompare(s.key)}
              className={`focus-visible:outline-brand rounded-full border px-3 py-1 focus-visible:outline-2 ${
                compared.includes(s.key)
                  ? "bg-accent text-on-accent border-transparent font-semibold"
                  : "border-line text-muted hover:text-ink"
              }`}
            >
              {s.name}
            </button>
          ))}
      </div>
      <dl className="grid grid-cols-2 gap-4 sm:grid-cols-4 xl:grid-cols-7">
        {shown.map((s) => (
          <div key={s.key} className="flex flex-col gap-0.5">
            <dt className="text-muted flex items-center gap-2 text-sm">
              <span
                aria-hidden="true"
                className="size-2.5 rounded-sm"
                style={{ background: s.color }}
              />
              {s.name}
            </dt>
            <dd
              className={`tabular-nums ${s.key === "portfolio" ? "text-xl font-semibold" : "text-lg"}`}
            >
              {formatPercent(data.totals[s.key] as string, hidden)}
            </dd>
          </div>
        ))}
        {drawn.map((c) => (
          <div key={c.key} className="flex flex-col gap-0.5">
            <dt className="text-muted flex items-center gap-2 text-sm">
              <span
                aria-hidden="true"
                className="size-2.5 rounded-sm"
                style={{ background: c.color }}
              />
              {c.name}
            </dt>
            <dd className="text-lg tabular-nums">
              {formatPercent(c.asset.total as string, hidden)}
            </dd>
          </div>
        ))}
        {mixIndex !== null && (
          <div className="flex flex-col gap-0.5">
            <dt className="text-muted flex items-center gap-2 text-sm">
              <span
                aria-hidden="true"
                className="size-2.5 rounded-sm"
                style={{ background: MIX_COLOR }}
              />
              Minha mistura
            </dt>
            <dd className="text-lg tabular-nums">{formatPercent(indexPct(mixIndex), hidden)}</dd>
          </div>
        )}
        <div className="flex flex-col gap-0.5">
          <dt className="text-muted text-sm">Maior queda</dt>
          <dd className="text-lg tabular-nums">{formatPercent(data.max_drawdown, hidden)}</dd>
        </div>
        {yearly !== null && (
          <div className="flex flex-col gap-0.5">
            <dt className="text-muted text-sm">Ao ano</dt>
            <dd className="text-lg tabular-nums">{formatPercent(yearly, hidden)}</dd>
          </div>
        )}
        {ofCdi !== null && (
          <div className="flex flex-col gap-0.5">
            <dt className="text-muted text-sm">Do CDI</dt>
            <dd className="text-lg tabular-nums">{hidden ? "•••" : `${ofCdi}%`}</dd>
          </div>
        )}
      </dl>
      {failed.length > 0 && (
        <p role="status" className="text-muted -mt-2 text-sm">
          Não deu para comparar com {failed.join(", ")}: faltou o preço desde o começo do período.
          Confira o código, escolha um período menor ou tente mais tarde.
        </p>
      )}
      {mix && !mainName && (
        <p className="text-muted -mt-2 text-xs">
          Minha mistura: {mixText(mix)}.
          {mixIndex === null && " Falta o dado de um desses índices neste período."}
        </p>
      )}
      {!mainName && indexes.length > 1 && (
        <ReferenceMixForm mix={mix} available={indexes} onChange={saveMix} />
      )}
      {(yearly !== null || ofCdi !== null) && (
        <p className="text-muted -mt-2 text-xs">
          Ao ano: o % do período convertido numa taxa anual equivalente (só com um ano ou mais). Do
          CDI: quanto a carteira fez do que o CDI rendeu no mesmo período (100% = igual ao CDI; some
          quando a carteira está no negativo).
        </p>
      )}

      {hidden ? (
        <p className="text-muted py-6 text-center text-sm">
          Gráfico escondido junto com os valores. Toque no olho no topo (&quot;Mostrar
          valores&quot;) para ver.
        </p>
      ) : (
        <IndexChart
          dates={data.points.map((p) => p.date)}
          labels={data.points.map((p) => formatMonth(p.date.slice(0, 7)))}
          titles={data.points.map((p) => formatDate(p.date))}
          series={series}
          ariaLabel="Rentabilidade acumulada da carteira e dos índices no período"
        />
      )}

      {!hidden && <MonthStats months={data.months} />}
      <YearTable
        rows={yearComparisons(
          data.years,
          [...shown, ...drawn].map((s) => s.key),
          data.assets,
        )}
        series={[...shown, ...drawn]}
        hidden={hidden}
      />
      <MonthTable rows={monthGrid(data.months, data.years)} hidden={hidden} />
      <div>
        <TableDownload
          hidden={hidden}
          screen="rentabilidade"
          what="a rentabilidade de cada mês"
          columns={RETURN_COLUMNS}
          rows={data.months}
        />
      </div>
    </>
  );
}

function tint(pct: string, peak: number): React.CSSProperties | undefined {
  const value = toChartNumber(pct);
  if (value === 0 || peak === 0) return undefined;
  const share = Math.round(8 + (Math.min(Math.abs(value), peak) / peak) * 30);
  // Divergente (skill dataviz): dois tons e zero sem cor; o número com sinal fica escrito.
  return {
    background: `color-mix(in oklab, var(${value > 0 ? "--gain" : "--loss"}) ${share}%, transparent)`,
  };
}

function MonthStats({ months }: { months: api.PortfolioReturns["months"] }) {
  const stats = returnStats(months);
  if (!stats) return null;
  return (
    <StatRow
      stats={[
        { label: "Meses positivos", value: `${stats.positive} de ${stats.months}` },
        {
          label: "Meses acima do CDI",
          value: stats.withCdi === 0 ? "Sem CDI" : `${stats.aboveCdi} de ${stats.withCdi}`,
        },
        {
          label: "Melhor mês",
          value: formatPercent(stats.best.amount),
          note: formatMonthLong(stats.best.key),
        },
        {
          label: "Pior mês",
          value: formatPercent(stats.worst.amount),
          note: formatMonthLong(stats.worst.key),
        },
      ]}
    />
  );
}

/** Cada ano da carteira ao lado dos índices marcados em "Comparar com". */
export function YearTable({
  rows,
  series,
  hidden,
}: {
  rows: YearComparison[];
  series: { key: string; name: string }[];
  hidden: boolean;
}) {
  const indexes = series.filter(
    (s) => s.key !== "portfolio" && rows.some((r) => r.indexes[s.key] !== undefined),
  );
  const main = series.find((s) => s.key === "portfolio")?.name ?? "Minha carteira";
  if (rows.length === 0 || indexes.length === 0) return null;
  return (
    <div className="flex flex-col gap-2">
      <h3 className="font-semibold">Ano a ano contra os índices</h3>
      <p className="text-muted text-sm">
        Embaixo de cada índice, quantos pontos percentuais a carteira ficou acima (+) ou abaixo (−)
        dele. O primeiro ano conta da primeira compra, e o atual vai até hoje
        {indexes.some((s) => s.key === "ipca") && "; o IPCA, até o último mês publicado"}.
      </p>
      <div
        tabIndex={0}
        role="region"
        aria-label="Rentabilidade de cada ano contra os índices (role para os lados)"
        className="focus-visible:outline-brand -mx-1 overflow-x-auto rounded-lg px-1 focus-visible:outline-2"
      >
        <table className="w-full text-sm">
          <thead className="text-muted text-xs">
            <tr>
              <th scope="col" className="py-2 pr-2 text-left font-medium">
                Ano
              </th>
              {[main, ...indexes.map((s) => s.name)].map((name) => (
                <th key={name} scope="col" className="px-2 py-2 text-right font-medium">
                  {name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-line divide-y">
            {rows.map((row) => (
              <tr key={row.year}>
                <th scope="row" className="py-2.5 pr-2 text-left font-semibold">
                  {row.year}
                </th>
                <td className="px-2 py-2.5 text-right font-semibold whitespace-nowrap tabular-nums">
                  {formatPercent(row.portfolio, hidden)}
                </td>
                {indexes.map((s) => {
                  const cell = row.indexes[s.key];
                  return (
                    <td
                      key={s.key}
                      className="px-2 py-2.5 text-right whitespace-nowrap tabular-nums"
                    >
                      {cell ? formatPercent(cell.pct, hidden) : "–"}
                      {cell && (
                        <span
                          className={`block text-xs ${
                            hidden
                              ? "text-muted"
                              : isNegative(cell.ahead)
                                ? "text-loss"
                                : "text-gain"
                          }`}
                        >
                          {formatPoints(cell.ahead, hidden)}
                        </span>
                      )}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function MonthTable({ rows, hidden }: { rows: YearRow[]; hidden: boolean }) {
  const peak = Math.max(
    0,
    ...rows.flatMap((r) => r.months.map((m) => (m ? Math.abs(toChartNumber(m.portfolio)) : 0))),
  );
  return (
    <div className="flex flex-col gap-2">
      <h3 className="font-semibold">Mês a mês</h3>
      <p className="text-muted text-sm">
        Histórico inteiro da carteira, mês a mês e no ano, com o CDI do mesmo período embaixo de
        cada número.
      </p>
      <div
        tabIndex={0}
        role="region"
        aria-label="Rentabilidade mês a mês (role para os lados)"
        className="focus-visible:outline-brand -mx-1 overflow-x-auto rounded-lg px-1 focus-visible:outline-2"
      >
        <table className="w-full min-w-[48rem] text-sm">
          <thead className="text-muted text-xs">
            <tr>
              <th scope="col" className="py-2 pr-2 text-left font-medium">
                Ano
              </th>
              {MONTHS.map((name) => (
                <th key={name} scope="col" className="px-1 py-2 text-right font-medium">
                  {name}
                </th>
              ))}
              <th scope="col" className="py-2 pl-2 text-right font-medium">
                No ano
              </th>
            </tr>
          </thead>
          <tbody className="divide-line divide-y">
            {rows.map((row) => (
              <tr key={row.year}>
                <th scope="row" className="py-2.5 pr-2 text-left font-semibold">
                  {row.year}
                </th>
                {row.months.map((cell, i) => (
                  <td
                    key={MONTHS[i]}
                    style={cell && !hidden ? tint(cell.portfolio, peak) : undefined}
                    className="text-ink px-1 py-2.5 text-right text-xs tabular-nums"
                  >
                    {cell ? formatPercent(cell.portfolio, hidden) : "–"}
                    {cell?.cdi && (
                      <span className="text-ink block text-xs">
                        CDI {formatPercent(cell.cdi, hidden)}
                      </span>
                    )}
                  </td>
                ))}
                <td className="py-2.5 pl-2 text-right text-xs tabular-nums">
                  <span className="block font-semibold">
                    {row.total ? formatPercent(row.total.portfolio, hidden) : "–"}
                  </span>
                  {row.total?.cdi && (
                    <span className="text-muted block">
                      CDI {formatPercent(row.total.cdi, hidden)}
                    </span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
