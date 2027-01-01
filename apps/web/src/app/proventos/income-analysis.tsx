"use client";

import { incomeAnalysisInReais } from "@/lib/in-reais";
import { useEffect, useId, useMemo, useRef, useState } from "react";

import { ColumnChart } from "@/components/charts/column-chart";
import { KIND_LABEL } from "@/components/income-form";
import { LoadError } from "@/components/load-error";
import { usePortfolio } from "@/components/portfolio-provider";
import * as api from "@/lib/api";
import { amountStats } from "@/lib/chart-stats";
import { subtractMoney, sumMoney } from "@/lib/decimal";
import { type IncomeMonth, MONTH_SERIES } from "@/lib/income-month";
import type { IncomePicks } from "@/lib/income-picks";
import { orderRows, type SortState } from "@/lib/table-sort";
import { Segmented } from "@/components/segmented";
import { SortHead } from "@/components/sort-head";
import type { IncomeAnalysis, IncomeGroup, IncomeKind } from "@/lib/api";
import { CLASS_LABEL } from "@/lib/classes";
import type { AssetClass } from "@/lib/api";
import type { CurrencyCode } from "@/lib/format";
import {
  formatCompactMoney,
  formatMoney,
  formatMonth,
  formatMonthLong,
  formatPerUnit,
  formatShare,
  toChartNumber,
} from "@/lib/format";
import type { IncomeFilterState, IncomeSplit, PeriodPreset } from "@/lib/income-filters";
import { analysisQuery, periodRange, toggle } from "@/lib/income-filters";
import { monthParts, rowsByMonth, splitParts } from "@/lib/income-split";
import { Pulse } from "@/components/card";
import { BTN_LINK, CARD, CHIP } from "@/components/ui";
import { partsText } from "@/lib/income-groups";
import { codeChoices, hasSubscriptionCodes, originLabel, originSummary } from "@/lib/income-origin";
import { type PaidFilters, paidByAsset } from "@/lib/income-paid";
import { todayIso } from "@/lib/forms";
import { PaidValue } from "./paid-account";
import { SubscriptionNote } from "./subscription-note";
import { count } from "@/lib/plural";

const PERIODS: { value: PeriodPreset | "custom"; label: string }[] = [
  { value: "12m", label: "12 meses" },
  { value: "year", label: "Este ano" },
  { value: "last_year", label: "Ano passado" },
  { value: "all", label: "Tudo" },
  { value: "custom", label: "Escolher" },
];
const SPLITS: { value: IncomeSplit | null; label: string; needsSubscription?: boolean }[] = [
  { value: null, label: "Não dividir" },
  { value: "class", label: "Classe" },
  { value: "kind", label: "Tipo" },
  { value: "sector", label: "Setor" },
  // Só quando há recibo ou direito agrupado com um fundo (ADR 0029).
  { value: "origin", label: "Normal × subscrição", needsSubscription: true },
  { value: "code", label: "Código", needsSubscription: true },
];
const GRAINS = [
  { value: "month", label: "Mensal" },
  { value: "year", label: "Anual" },
] as const;
const PAID_COLUMNS = [
  ["total", "Total"],
  ["mean", "Média por mês"],
  ["unit", "Média por cota"],
  ["months", "Meses com provento"],
  ["share", "% do total"],
] as const;
type PaidColumn = "ticker" | "total" | "mean" | "unit" | "months" | "share";
const INPUT =
  "border-line bg-bg focus-visible:outline-brand rounded-xl border px-3 py-2 text-base focus-visible:outline-2 sm:text-sm";
const TICKERS_SHOWN = 15;

type Loaded =
  | { kind: "loading" }
  | { kind: "error"; message: string }
  // `query` e `revision` de quando chegou: diferentes dos atuais = números a atualizar.
  | {
      kind: "ready";
      data: IncomeAnalysis;
      query: string;
      split: IncomeSplit | null;
      revision: unknown;
      applied: PaidFilters;
    };

const kindLabel = (key: string) => KIND_LABEL[key as IncomeKind] ?? key;
const sectorLabel = (key: string) => key || "Sem setor";
const codeLabel = (key: string) => key;
const SPLIT_NAME = {
  class: (key: string) => CLASS_LABEL[key as AssetClass] ?? key,
  kind: kindLabel,
  sector: sectorLabel,
  origin: originLabel,
  code: codeLabel,
};

/**
 * Análise de proventos com filtros (tipo, classe, setor, ativo e período): os números, o
 * mês a mês e os agrupamentos reagem ao filtro, e "Dividir por" empilha cada mês. As contas (totais, média mensal do período,
 * participação) vêm prontas da API, em Decimal.
 *
 * No alto, o mês em curso (`now`); no gráfico por mês sem divisão, a coluna dele empilha o
 * recebido, o confirmado e a projeção. No celular, os filtros e as listas se abrem num toque.
 */
export function IncomeAnalysisCard({
  currency,
  rate = null,
  hidden,
  firstIncome,
  revision,
  events,
  picks,
  today,
  month,
  now,
}: {
  currency: CurrencyCode;
  /** Em "Tudo", a cotação que soma os dólares em reais. */
  rate?: string | null;
  hidden: boolean;
  /** Data do primeiro provento (para o período "Tudo"). */
  firstIncome: string | null;
  /** Muda quando os proventos mudam (registro, exclusão): a análise recarrega. */
  revision: unknown;
  /** Os proventos um a um, na moeda da tela: abrem a conta de cada ativo. */
  events: readonly api.IncomeEventItem[];
  /** O filtro da tela: tipo, classe e ativo. */
  picks: IncomePicks;
  today: string;
  /** O mês em curso, com o filtro da tela. */
  month: IncomeMonth;
  /** O quadro do mês em curso. */
  now: React.ReactNode;
}) {
  const id = useId();
  const [open, setOpen] = useState(false); // só no celular
  const { retry, data: portfolio } = usePortfolio();
  const classNames = useMemo(
    () => new Map((portfolio?.custom_classes ?? []).map((c) => [c.id, c.name])),
    [portfolio?.custom_classes],
  );
  // A classe criada pela pessoa vem pelo id (ADR 0035).
  const classLabel = (key: string) =>
    classNames.get(key) ?? CLASS_LABEL[key as AssetClass] ?? "Classe apagada";
  const [preset, setPreset] = useState<PeriodPreset | "custom">("12m");
  const initial = periodRange("12m", new Date());
  const [custom, setCustom] = useState(initial);
  const { kinds, classes, tickers } = picks;
  const [sectors, setSectors] = useState<string[]>([]);
  const [codes, setCodes] = useState<string[]>([]);
  const [byCode, setByCode] = useState(false);
  /** Setor e código são de vez em quando: começam fechados. */
  const [showFilters, setShowFilters] = useState(false);
  const [grain, setGrain] = useState<"month" | "year">("month");
  const [sort, setSort] = useState<SortState<PaidColumn>>({ key: "total", down: true });
  const [split, setSplit] = useState<IncomeSplit | null>(null);
  const [loaded, setLoaded] = useState<Loaded>({ kind: "loading" });
  const [showAll, setShowAll] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const latest = useRef(0);

  const period = preset === "custom" ? custom : periodRange(preset, new Date(), firstIncome);
  const filters: IncomeFilterState = { ...period, kinds, classes, tickers, sectors, codes, split };
  const query = analysisQuery(filters);
  // O que a resposta usou: com o filtro trocado, a tela ainda mostra a consulta anterior.
  const { start, end } = period;
  const applied = useMemo(() => ({ start, end, kinds, codes }), [start, end, kinds, codes]);

  useEffect(() => {
    // Só a resposta do pedido mais recente vale (filtros trocados em sequência).
    const request = ++latest.current;
    api.getIncomeAnalysis(query).then(
      (data) => {
        if (request === latest.current)
          setLoaded({ kind: "ready", data, query, split, revision, applied });
      },
      async (error: unknown) => {
        if (request !== latest.current) return;
        if (error instanceof api.UnauthorizedError) {
          await retry(); // sessão expirada: a moldura leva ao login
          return;
        }
        setLoaded({
          kind: "error",
          message: error instanceof Error ? error.message : "Não foi possível carregar.",
        });
      },
    );
  }, [query, split, applied, attempt, revision, retry]);

  const raw = loaded.kind === "ready" ? loaded.data : null;
  const data = useMemo(() => (raw && rate ? incomeAnalysisInReais(raw, rate) : raw), [raw, rate]);
  // Filtro trocado ou provento novo: os números na tela ainda são da consulta anterior.
  const updating =
    loaded.kind === "ready" && (loaded.query !== query || loaded.revision !== revision);
  const chosen = sectors.length + codes.length;
  const money = (value: string) => formatMoney(value, currency, hidden);
  const ofCurrency = <T extends { currency: string }>(items: T[]) =>
    items.filter((item) => item.currency === currency);

  const total = data?.totals.find((t) => t.currency === currency);
  const months = useMemo(() => (data ? ofCurrency(data.by_month) : []), [data, currency]); // eslint-disable-line react-hooks/exhaustive-deps
  const best = amountStats(months.map((m) => ({ key: m.month, amount: m.amount })))?.best;
  const hasGroups = data ? hasSubscriptionCodes(data.available_codes) : false;
  // "Por ativo" com cada código à parte (KNRI11, KNRI12, KNRI13) em vez de juntos.
  const byTicker = data ? ofCurrency(byCode && hasGroups ? data.by_code : data.by_ticker) : [];
  const usedFilters = loaded.kind === "ready" ? loaded.applied : null;
  const separate = byCode && hasGroups;
  const paid = useMemo(() => {
    const mains = new Map(raw?.available_codes.map((o) => [o.code, o.main]));
    const mainOf = (code: string) => (separate ? code : (mains.get(code) ?? code));
    const mine = events.filter((event) => event.currency === currency);
    return usedFilters ? paidByAsset(mine, usedFilters, mainOf, todayIso()) : null;
  }, [events, usedFilters, raw, separate, currency]);
  const ordered = orderRows(
    byTicker,
    (group) => {
      if (sort.key === "ticker") return group.key;
      if (sort.key === "mean") return toChartNumber(group.monthly_average);
      if (sort.key === "months") return group.months_paid;
      if (sort.key === "unit") {
        const unit = paid?.get(group.key)?.unit;
        return unit ? Number(unit.average) : null;
      }
      return toChartNumber(group.total);
    },
    sort.down,
  );
  const origin = data ? originSummary(data, currency) : null;
  const codeOptions = data ? codeChoices(data.available_codes, tickers, codes) : [];
  const receipts = new Set(
    (data?.available_codes ?? []).filter((o) => o.code !== o.main).map((o) => o.code),
  );
  const codeName = (code: string) => (receipts.has(code) ? `${code} (subscrição)` : code);
  // Média móvel de 12 meses por mês (com os mesmos filtros, inclusive antes do período).
  const rollingOf = new Map(
    (data ? ofCurrency(data.rolling_average) : []).map((r) => [r.month, r]),
  );
  const rollingText = (month: string) => {
    const r = rollingOf.get(month);
    if (!r) return "—";
    return money(r.amount) + (r.months < 12 ? ` (${count(r.months, "mês", "meses")})` : "");
  };

  // A divisão dos números na tela (a da consulta anterior enquanto a nova carrega).
  const shownSplit = loaded.kind === "ready" ? loaded.split : null;
  const parts =
    data && shownSplit
      ? splitParts(
          data,
          shownSplit,
          currency,
          shownSplit === "class" ? classLabel : SPLIT_NAME[shownSplit],
          portfolio?.custom_classes,
        )
      : [];
  const yearly = grain === "year";
  const splitRows =
    data && parts.length > 0
      ? rowsByMonth(
          yearly
            ? { month_split: data.month_split.map((r) => ({ ...r, month: r.month.slice(0, 4) })) }
            : data,
          currency,
        )
      : null;
  const periods = yearly ? byYear(months) : months;
  // O mês em curso com o que falta cair. Setor e código não chegam à projeção: aí, só o recebido.
  const current = today.slice(0, 7);
  const projecting =
    !yearly &&
    parts.length === 0 &&
    chosen === 0 &&
    month.total !== month.received &&
    periods.some((m) => m.month === current);
  const isNow = (key: string) => projecting && key === current;
  const closed = periods.filter((m) => m.month < current).at(-1);
  const bars = (key: string, amount: string) => {
    if (projecting) {
      const shown = key === current ? [month.received, month.sure, month.guess] : [amount];
      return {
        values: [0, 1, 2].map((i) => toChartNumber(shown[i] ?? "0")),
        texts: [0, 1, 2].map((i) => (shown[i] ? money(shown[i]) : "—")),
      };
    }
    if (!splitRows) return { values: [toChartNumber(amount)], texts: [money(amount)] };
    const paid = monthParts(splitRows.get(key) ?? [], parts);
    return {
      values: paid.map((p) => toChartNumber(p.amount)),
      texts: paid.map((p) =>
        p.percent === null ? "—" : `${money(p.amount)} (${formatShare(p.percent, hidden)})`,
      ),
    };
  };

  return (
    <section aria-labelledby={`${id}-titulo`} className={CARD}>
      <div>
        <h2 id={`${id}-titulo`} className="font-display text-lg font-semibold">
          O que você recebeu e o que esperar
        </h2>
        <p className="text-muted text-sm">
          A média mensal divide o total por todos os meses do período, inclusive os sem provento. No
          gráfico, o traço de cada mês é a média dos 12 meses que terminam nele.
        </p>
      </div>

      {now}

      <button
        type="button"
        aria-expanded={open}
        aria-controls={`${id}-periodo`}
        onClick={() => setOpen(!open)}
        className={`${BTN_LINK} self-start md:hidden`}
      >
        {open ? "Recolher o que você recebeu" : "Ver o que você recebeu, por mês e por ativo"}
      </button>
      <div
        id={`${id}-periodo`}
        className={`${open ? "flex" : "hidden md:flex"} min-w-0 flex-col gap-4`}
      >
        {/* Filtros numa linha acima dos gráficos (quebra no celular). */}
        <div className="flex flex-col gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-muted text-sm">Período</span>
            <div role="group" aria-label="Período" className="flex flex-wrap gap-1.5">
              {PERIODS.map((option) => (
                <button
                  key={option.value}
                  type="button"
                  aria-pressed={preset === option.value}
                  onClick={() => setPreset(option.value)}
                  className={CHIP}
                >
                  {option.label}
                </button>
              ))}
            </div>
            {preset === "custom" && (
              <span className="flex flex-wrap items-center gap-2 text-sm">
                <label htmlFor={`${id}-inicio`}>De</label>
                <input
                  id={`${id}-inicio`}
                  type="month"
                  value={custom.start}
                  max={custom.end}
                  onChange={(event) => {
                    const start = event.target.value;
                    // Início depois do fim: o fim acompanha (a API recusaria o período).
                    if (start) setCustom({ start, end: start > custom.end ? start : custom.end });
                  }}
                  className={INPUT}
                />
                <label htmlFor={`${id}-fim`}>até</label>
                <input
                  id={`${id}-fim`}
                  type="month"
                  value={custom.end}
                  min={custom.start}
                  onChange={(event) => {
                    const end = event.target.value;
                    if (end) setCustom({ start: end < custom.start ? end : custom.start, end });
                  }}
                  className={INPUT}
                />
              </span>
            )}
          </div>
          {data && (data.available_sectors.length > 1 || codeOptions.length > 1) && (
            <button
              type="button"
              aria-expanded={showFilters}
              aria-controls={`${id}-filtros`}
              onClick={() => setShowFilters(!showFilters)}
              className={`${BTN_LINK} self-start`}
            >
              {showFilters ? "Fechar" : codeOptions.length > 1 ? "Setor e código" : "Setor"}
              {chosen > 0 && ` (${chosen} em uso)`}
            </button>
          )}
          {data && (
            <div
              id={`${id}-filtros`}
              className={`${showFilters ? "flex" : "hidden"} flex-col gap-3`}
            >
              <ChipGroup
                label="Setor"
                options={data.available_sectors}
                chosen={sectors}
                name={sectorLabel}
                onToggle={(value) => setSectors(toggle(sectors, value))}
              />
              <ChipGroup
                label="Código"
                options={codeOptions}
                chosen={codes}
                name={codeName}
                onToggle={(value) => setCodes(toggle(codes, value))}
              />
            </div>
          )}
        </div>

        {loaded.kind === "loading" && (
          <Pulse label="Carregando a análise dos proventos…" className="bg-mist h-56 rounded-xl" />
        )}
        {loaded.kind === "error" && (
          <LoadError
            message={loaded.message}
            onRetry={async () => {
              setLoaded({ kind: "loading" });
              setAttempt((n) => n + 1);
            }}
            className="bg-mist"
          />
        )}
        {data && !total && (
          <p className="text-muted text-sm">
            Nenhum provento{rate ? "" : currency === "BRL" ? " em reais" : " em dólares"} com esses
            filtros no período.
          </p>
        )}
        {data && total && (
          <div
            aria-busy={updating}
            className={`flex flex-col gap-5 transition-opacity ${updating ? "opacity-60" : ""}`}
          >
            {updating && (
              <p role="status" className="text-muted text-sm">
                Atualizando com os filtros escolhidos…
              </p>
            )}
            <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              <Stat label={`Total (${formatMonth(data.start)} a ${formatMonth(data.end)})`}>
                {money(total.total)}
              </Stat>
              <Stat
                label={`Média por mês (${data.months_count} ${data.months_count === 1 ? "mês" : "meses"})`}
              >
                {money(total.monthly_average)}
              </Stat>
              {best && (
                <Stat label={`Melhor mês (${formatMonth(best.key)})`}>{money(best.amount)}</Stat>
              )}
              {byTicker[0] && (
                <Stat label="Ativo que mais pagou no período">
                  {byTicker[0].key} · {money(byTicker[0].total)}
                </Stat>
              )}
            </dl>

            {origin && (
              <SubscriptionNote
                summary={origin}
                money={money}
                hidden={hidden}
                separated={split === "origin" || split === "code"}
                onSeparate={() => setSplit("origin")}
              />
            )}

            <div className="flex flex-col gap-1">
              <div className="flex flex-wrap items-center gap-2">
                {byYear(months).length > 1 && (
                  <Segmented
                    label="Uma coluna por mês ou por ano"
                    options={GRAINS}
                    value={grain}
                    onChange={setGrain}
                  />
                )}
                <span className="text-muted text-sm">Dividir por</span>
                <div role="group" aria-label="Dividir por" className="flex flex-wrap gap-1.5">
                  {SPLITS.filter((option) => !option.needsSubscription || hasGroups).map(
                    (option) => (
                      <button
                        key={option.label}
                        type="button"
                        aria-pressed={split === option.value}
                        onClick={() => setSplit(option.value)}
                        className={CHIP}
                      >
                        {option.label}
                      </button>
                    ),
                  )}
                </div>
              </div>
              {split === "sector" && (
                <p className="text-muted text-xs">
                  O setor vem do cadastro dos ativos; nos FIIs, é o tipo do fundo (Tijolo, Papel).
                </p>
              )}
            </div>

            <ColumnChart
              hidden={hidden}
              stacked={parts.length > 0 || projecting}
              // As partes e, com a pilha, o "Total do mês" (depois do traço da média móvel).
              footer={
                yearly
                  ? undefined
                  : {
                      total: parts.length > 0 ? [...parts.map((_, i) => i), parts.length + 1] : [0],
                      mean: parts.length > 0 ? [...parts.map((_, i) => i), parts.length + 1] : [0],
                    }
              }
              columnName={yearly ? "Ano" : "Mês"}
              extraNames={[
                ...(parts.length > 0 || projecting
                  ? [yearly ? "Total do ano" : "Total do mês"]
                  : []),
                ...(yearly ? [] : ["Diferença da média"]),
              ]}
              markers={periods.map((m) => {
                // O mês em curso ainda vai encher: o traço dele é o do último mês fechado.
                const r = rollingOf.get(isNow(m.month) && closed ? closed.month : m.month);
                return r ? toChartNumber(r.amount) : null;
              })}
              compare
              ariaLabel={`Proventos por ${yearly ? "ano" : "mês"} no período filtrado, em ${currency === "BRL" ? "reais" : "dólares"}`}
              series={[
                ...(parts.length > 0
                  ? parts.map((p) => ({ name: p.label, colorClass: p.colorClass }))
                  : projecting
                    ? [MONTH_SERIES.received, MONTH_SERIES.sure, MONTH_SERIES.guess]
                    : [{ name: "Recebido", colorClass: "bg-series-1" }]),
                ...(yearly
                  ? []
                  : [
                      {
                        name: "Média dos 12 meses até o mês",
                        colorClass: "bg-ink",
                        kind: "mark" as const,
                      },
                    ]),
              ]}
              formatTick={(value) => formatCompactMoney(value, currency, hidden)}
              columns={periods.map((m) => {
                const { values, texts } = bars(m.month, m.amount);
                return {
                  key: m.month,
                  label: yearly ? m.month : formatMonth(m.month),
                  title: yearly ? m.month : formatMonthLong(m.month),
                  values,
                  texts: yearly
                    ? texts
                    : [...texts, rollingText(isNow(m.month) && closed ? closed.month : m.month)],
                  extras: [
                    ...(parts.length > 0 || projecting
                      ? [money(isNow(m.month) ? month.total : m.amount)]
                      : []),
                    ...(yearly
                      ? []
                      : [
                          rollingOf.has(m.month) && !isNow(m.month)
                            ? money(subtractMoney(m.amount, rollingOf.get(m.month)!.amount))
                            : "—",
                        ]),
                  ],
                };
              })}
            />

            <div className="grid gap-5 lg:grid-cols-2">
              <ShareList
                title="Por classe"
                groups={ofCurrency(data.by_class)}
                name={classLabel}
                money={money}
                hidden={hidden}
              />
              <ShareList
                title="Por tipo"
                groups={ofCurrency(data.by_kind)}
                name={kindLabel}
                money={money}
                hidden={hidden}
              />
              <ShareList
                title="Por setor"
                groups={ofCurrency(data.by_sector)}
                name={sectorLabel}
                money={money}
                hidden={hidden}
              />
            </div>

            {hasGroups && (
              <button
                type="button"
                aria-pressed={byCode}
                onClick={() => setByCode(!byCode)}
                className="text-brand self-start text-sm font-medium underline underline-offset-2"
              >
                {byCode ? "Juntar a subscrição com o fundo" : "Ver cada código à parte"}
              </button>
            )}
            <div
              role="region"
              tabIndex={0}
              aria-label="Proventos por ativo no período"
              className="focus-visible:outline-brand relative overflow-x-auto rounded-md focus-visible:outline-2"
            >
              <table className="w-full min-w-[42rem] text-left text-sm">
                <caption className="mb-2 text-left font-semibold">
                  {byCode && hasGroups ? "Por código" : "Por ativo"}
                  <span className="text-muted block text-xs font-normal">
                    Passe o mouse ou toque num valor para ver o que entrou na conta, mês a mês.
                  </span>
                </caption>
                <thead className="text-muted text-xs">
                  <tr>
                    <SortHead
                      column="ticker"
                      label={separate ? "Código" : "Ativo"}
                      text
                      className="pr-3"
                      sort={sort}
                      onSort={setSort}
                    />
                    {PAID_COLUMNS.map(([column, label]) => (
                      <SortHead
                        key={column}
                        column={column}
                        label={label}
                        className="pr-3 text-right last:pr-0"
                        sort={sort}
                        onSort={setSort}
                      />
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {(showAll ? ordered : ordered.slice(0, TICKERS_SHOWN)).map((group) => {
                    const mine = paid?.get(group.key);
                    const account = {
                      group,
                      paid: mine,
                      months: data.months_count,
                      currency,
                      hidden,
                    };
                    return (
                      <tr key={group.key} className="border-line border-t">
                        <th scope="row" className="py-1.5 pr-3 font-semibold">
                          {byCode && hasGroups ? codeName(group.key) : group.key}
                          {partsText(group.key, group.parts, money) && (
                            <span className="text-muted block text-xs font-normal">
                              {partsText(group.key, group.parts, money)}
                            </span>
                          )}
                        </th>
                        <td className="py-1.5 pr-3 text-right tabular-nums">
                          <PaidValue {...account} name="total" value={money(group.total)} />
                        </td>
                        <td className="py-1.5 pr-3 text-right tabular-nums">
                          <PaidValue
                            {...account}
                            name="média por mês"
                            value={money(group.monthly_average)}
                          />
                        </td>
                        <td className="py-1.5 pr-3 text-right tabular-nums">
                          {mine?.unit ? (
                            <>
                              <PaidValue
                                {...account}
                                name="média por cota"
                                value={formatPerUnit(mine.unit.average, currency, hidden)}
                              />
                              {!hidden && mine.unit.min.unit !== mine.unit.max.unit && (
                                <span className="text-muted block text-xs">
                                  {formatPerUnit(mine.unit.min.unit, currency)} a{" "}
                                  {formatPerUnit(mine.unit.max.unit, currency)}
                                </span>
                              )}
                            </>
                          ) : (
                            "—"
                          )}
                        </td>
                        <td className="py-1.5 pr-3 text-right tabular-nums">
                          {group.months_paid === null
                            ? "—"
                            : `${group.months_paid} de ${data.months_count}`}
                        </td>
                        <td className="py-1.5 text-right tabular-nums">
                          {formatShare(group.share_pct, hidden)}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            {byTicker.length > TICKERS_SHOWN && (
              <button
                type="button"
                onClick={() => setShowAll(!showAll)}
                className="text-brand self-start text-sm font-medium underline underline-offset-2"
              >
                {showAll
                  ? "Mostrar menos"
                  : `Ver os ${byTicker.length} ${byCode && hasGroups ? "códigos" : "ativos"}`}
              </button>
            )}
          </div>
        )}
      </div>
    </section>
  );
}

/** Os meses somados por ano, com o ano no lugar do mês. */
function byYear(months: readonly { month: string; amount: string }[]) {
  const years = new Map<string, string[]>();
  for (const { month, amount } of months) {
    const year = month.slice(0, 4);
    years.set(year, [...(years.get(year) ?? []), amount]);
  }
  return [...years].map(([month, amounts]) => ({ month, amount: sumMoney(amounts) }));
}

function ChipGroup({
  label,
  options,
  chosen,
  name,
  onToggle,
}: {
  label: string;
  options: string[];
  chosen: string[];
  name: (key: string) => string;
  onToggle: (value: string) => void;
}) {
  if (options.length < 2) return null; // com uma opção só, filtrar não muda nada
  return (
    <div className="flex flex-wrap items-center gap-2">
      <span className="text-muted text-sm">{label}</span>
      <div role="group" aria-label={label} className="flex flex-wrap gap-1.5">
        {options.map((option) => {
          const on = chosen.includes(option);
          return (
            <button
              key={option}
              type="button"
              aria-pressed={on}
              onClick={() => onToggle(option)}
              className={CHIP}
            >
              {name(option)}
            </button>
          );
        })}
      </div>
    </div>
  );
}

function Stat({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="bg-mist flex flex-col gap-1 rounded-xl p-4">
      <dt className="text-muted text-sm">{label}</dt>
      <dd className="font-display text-xl font-semibold tabular-nums">{children}</dd>
    </div>
  );
}

/** Participação de cada grupo: barra de um tom só (magnitude) + valores em texto. */
function ShareList({
  title,
  groups,
  name,
  money,
  hidden,
}: {
  title: string;
  groups: IncomeGroup[];
  name: (key: string) => string;
  money: (value: string) => string;
  hidden: boolean;
}) {
  return (
    <div className="flex flex-col gap-2">
      <h3 className="font-semibold">{title}</h3>
      <ul className="flex flex-col gap-2.5">
        {groups.map((group) => (
          <li key={group.key} className="flex flex-col gap-1 text-sm">
            <span className="flex items-baseline justify-between gap-3">
              <span>{name(group.key)}</span>
              <span className="tabular-nums">
                {money(group.total)}{" "}
                <span className="text-muted">· {formatShare(group.share_pct, hidden)}</span>
              </span>
            </span>
            <span aria-hidden="true" className="bg-mist h-2 overflow-hidden rounded-full">
              <span
                className="bg-series-1 block h-full rounded-full"
                style={{ width: hidden ? "0%" : `${Math.min(100, Number(group.share_pct))}%` }}
              />
            </span>
            <span className="text-muted text-xs">
              Média por mês {money(group.monthly_average)}
              {group.months_paid !== null &&
                ` · ${group.months_paid} ${group.months_paid === 1 ? "mês" : "meses"} com provento`}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}
