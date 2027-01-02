"use client";

import { useState } from "react";

import { TreemapChart, type TreemapGroup } from "@/components/charts/treemap-chart";
import { ClassMonths } from "@/components/class-months";
import { SignedMoney } from "@/components/finance";
import { Segmented } from "@/components/segmented";
import type { AssetClass, CurrencySummary, CustomClass, MonthlyGains, Position } from "@/lib/api";
import { classColor, classKey, classNameOf, classOptions } from "@/lib/class-key";
import { CLASS_LABEL } from "@/lib/classes";
import {
  formatMoney,
  formatShare,
  isNegative,
  toChartNumber,
  type CurrencyCode,
} from "@/lib/format";
import { gainSteps, waterfallBars } from "@/lib/insights";
import { dayTint } from "@/lib/treemap";

const VIEWS = [
  { value: "class", label: "Por classe" },
  { value: "day", label: "Variação de hoje" },
] as const;
const CLASS_ORDER = Object.keys(CLASS_LABEL) as AssetClass[];

/**
 * Composição e ganho (plano 2026-11-30, fase 5): onde a carteira está concentrada (mapa
 * de blocos classe → ativo, pelo valor de hoje ou o custo sem cotação) e de onde veio o
 * ganho (cascata: valorização das posições, resultado das vendas e proventos até o
 * ganho total). Toda a carteira na moeda escolhida. Oculto, somem os desenhos (as
 * proporções e a direção contariam os valores) e os números.
 */
export function PortfolioComposition({
  positions,
  summary,
  currency,
  hidden,
  custom = [],
  months,
}: {
  positions: Position[];
  summary: CurrencySummary;
  /** Classes criadas pela pessoa: cada uma é um grupo. */
  custom?: CustomClass[];
  currency: CurrencyCode;
  hidden: boolean;
  /** O ganho mês a mês; sem ele (cotações desligadas ou ainda carregando), só a cascata. */
  months?: MonthlyGains["months"];
}) {
  const [view, setView] = useState<"class" | "day">("class");
  const hasDay = positions.some((p) => p.day_change_pct !== null);
  const byDay = hasDay && view === "day";
  const open = positions.filter((p) => toChartNumber(p.market_value ?? p.total_cost) > 0);
  // As classes das duas moedas: em "Tudo", ações e stocks aparecem lado a lado.
  const options = new Map(
    (["BRL", "USD"] as const)
      .flatMap((each) => classOptions(each, custom, CLASS_ORDER))
      .map((c) => [classKey(c), c]),
  );
  const groups: TreemapGroup[] = [...options.values()]
    .filter((c) => open.some((p) => classKey(p) === classKey(c)))
    .map((c) => ({
      key: classKey(c),
      label: classNameOf(c),
      color: classColor(c, custom),
      items: open
        .filter((p) => classKey(p) === classKey(c))
        .map((p) => ({
          key: p.ticker,
          label: p.ticker,
          value: toChartNumber(p.market_value ?? p.total_cost),
          valueText: formatMoney(p.market_value ?? p.total_cost, currency, hidden),
          shareText: formatShare(p.weight_pct, hidden),
          ...(byDay ? { day: dayTint(p.day_change_pct) } : {}),
        })),
    }));

  return (
    <section
      aria-labelledby="composicao"
      className="bg-surface grid gap-8 rounded-2xl p-5 sm:p-6 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]"
    >
      <div className="flex flex-col gap-3">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0 flex-1 basis-64">
            <h2 id="composicao" className="font-display text-lg font-semibold">
              Onde a carteira está concentrada
            </h2>
            <p className="text-muted text-sm">
              Cada bloco é um ativo, do tamanho do que ele vale hoje (o custo, sem cotação),
              agrupado pela classe. O % é sobre a carteira inteira, que soma também a renda fixa.
            </p>
          </div>
          {hasDay && !hidden && (
            <Segmented label="Cor dos blocos" options={VIEWS} value={view} onChange={setView} />
          )}
        </div>
        {groups.length === 0 ? (
          <p className="text-muted text-sm">Nenhuma posição aberta nesta moeda.</p>
        ) : hidden ? (
          <Hidden />
        ) : (
          <TreemapChart groups={groups} ariaLabel="Ativos por classe, pelo valor de hoje" />
        )}
      </div>
      <div className="flex min-w-0 flex-col gap-8">
        <GainWaterfall summary={summary} currency={currency} hidden={hidden} />
        {months && months.length > 0 && (
          <ClassMonths months={months} currency={currency} hidden={hidden} custom={custom} />
        )}
      </div>
    </section>
  );
}

function Hidden() {
  return (
    <p className="text-muted py-6 text-center text-sm">
      Gráfico escondido junto com os valores. Toque no olho no topo (&quot;Mostrar valores&quot;)
      para ver.
    </p>
  );
}

function GainWaterfall({
  summary,
  currency,
  hidden,
}: {
  summary: CurrencySummary;
  currency: CurrencyCode;
  hidden: boolean;
}) {
  const { steps, total, withoutQuotes, missingQuotes } = gainSteps(summary);
  const { bars, top, bottom } = waterfallBars(steps.map((s) => s.amount));
  const span = top - bottom;
  const y = (value: number) => ((top - value) / span) * 100;
  const columns = [
    ...steps.map((s) => ({ key: s.key, label: s.label, amount: s.amount })),
    { key: "total", label: "Ganho total", amount: total },
  ].map((c, i) => ({
    ...c,
    ...bars[i],
    // Ganho ou perda pelo sinal (com seta e texto no valor, nunca só a cor).
    color: isNegative(c.amount) ? "var(--loss)" : "var(--gain)",
  }));
  const note = withoutQuotes
    ? " Sem as cotações ligadas, o resultado das posições fica de fora."
    : missingQuotes > 0
      ? ` ${missingQuotes} ${missingQuotes === 1 ? "ativo sem cotação ficou" : "ativos sem cotação ficaram"} fora do resultado das posições.`
      : "";

  return (
    <div className="flex flex-col gap-3">
      <div>
        <h2 className="font-display text-lg font-semibold">De onde veio o ganho</h2>
        <p className="text-muted text-sm">
          Resultado das posições abertas, lucro nas vendas e proventos, somando no ganho total.
          {note}
        </p>
      </div>
      {hidden ? (
        <Hidden />
      ) : (
        <figure aria-label="De onde veio o ganho" className="flex flex-col gap-2">
          <div aria-hidden="true" className="relative h-56">
            <div
              className="border-muted/50 absolute inset-x-0 border-t"
              style={{ top: `${y(0)}%` }}
            />
            <ol
              className="absolute inset-0 grid gap-3"
              style={{ gridTemplateColumns: `repeat(${columns.length}, minmax(0, 1fr))` }}
            >
              {columns.map((c) => (
                <li key={c.key} className="relative">
                  <span
                    className={`absolute inset-x-[15%] rounded-[4px] ${c.key === "total" ? "" : "opacity-80"}`}
                    style={{
                      top: `${y(c.high)}%`,
                      height: `max(2px, ${((c.high - c.low) / span) * 100}%)`,
                      background: c.color,
                    }}
                  />
                </li>
              ))}
            </ol>
          </div>
          {/* Rótulos: em colunas a partir de sm; no celular, uma lista (os valores não cabem). */}
          <ol
            className="hidden gap-3 text-xs sm:grid"
            style={{ gridTemplateColumns: `repeat(${columns.length}, minmax(0, 1fr))` }}
          >
            {columns.map((c) => (
              <li key={c.key} className="flex flex-col items-center gap-0.5 text-center">
                <Value amount={c.amount} currency={currency} hidden={hidden} />
                <span className="text-muted">{c.label}</span>
              </li>
            ))}
          </ol>
          <dl className="divide-line flex flex-col divide-y text-sm sm:hidden">
            {columns.map((c) => (
              <div key={c.key} className="flex items-baseline justify-between gap-3 py-1.5">
                <dt className="text-muted">{c.label}</dt>
                <dd>
                  <Value amount={c.amount} currency={currency} hidden={hidden} />
                </dd>
              </div>
            ))}
          </dl>
        </figure>
      )}
    </div>
  );
}

function Value({
  amount,
  currency,
  hidden,
}: {
  amount: string;
  currency: CurrencyCode;
  hidden: boolean;
}) {
  return (
    <SignedMoney
      amount={amount}
      currency={currency}
      hidden={hidden}
      className="text-sm sm:text-xs"
      gainLabel="ganho"
      lossLabel="perda"
    />
  );
}
