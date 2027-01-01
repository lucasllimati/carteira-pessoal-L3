"use client";

import { useCallback, useState } from "react";

import { type ChartSeries, ColumnChart } from "@/components/charts/column-chart";
import { LoadError } from "@/components/load-error";
import { Segmented } from "@/components/segmented";
import { BTN_LINK, CARD, CARD_TITLE, KPI_2, KPI_LABEL, ROW_LINK, SUBTITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { subtractMoney, toCents } from "@/lib/decimal";
import {
  biggestMoves,
  canCompare,
  currenciesOf,
  cutDay,
  type GroupBy,
  type GroupRow,
  groupRows,
  monthBefore,
  piecesOf,
  timeline,
  totalOf,
  untilCut,
  type Way,
} from "@/lib/entry-insights";
import type { FinanceCategory } from "@/lib/finance";
import { todayIso } from "@/lib/forms";
import {
  formatCompactMoney,
  formatDate,
  formatMoney,
  formatMonth,
  formatMonthLong,
  toChartNumber,
} from "@/lib/format";
import { WAY_LABELS, waysById } from "@/lib/payment-ways";
import { count } from "@/lib/plural";
import type { Filters } from "@/lib/transaction-filters";
import { whenFree } from "@/lib/when-free";

const TOP = 8;
type View = "groups" | "time";
const SERIES: Record<Way, ChartSeries> = {
  in: { name: "Entrou", colorClass: "bg-series-1" },
  out: { name: "Saiu", colorClass: "bg-series-2" },
};
const zero = (value: string) => toCents(value) === BigInt(0);
const abs = (value: string) => value.replace("-", "");

type Ways = ReadonlyMap<string, api.PaymentWay>;
type Common = {
  /** Os que a lista mostra, já filtrados. */
  items: api.FinanceTransaction[];
  filters: Filters;
  month: string;
  accounts: api.FinanceAccount[];
  categories: FinanceCategory[];
  subcategories: api.Subcategory[];
  hidden: boolean;
  /** Tocar num grupo filtra a lista por ele. */
  onFilter: (patch: Partial<Filters>) => void;
};

/** Os gráficos do que está filtrado em Lançamentos; fechado, não lê nem calcula nada. */
export function EntryInsights({
  keep,
  onPath,
  ...common
}: Common & {
  /** O mesmo filtro da lista, para o período anterior. */
  keep: (item: api.FinanceTransaction, ways: Ways) => boolean;
  onPath: () => void;
}) {
  const [open, setOpen] = useState(false);
  return (
    <section aria-labelledby="graficos" className={CARD}>
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
        <div className="min-w-0 flex-1 basis-56">
          <h2 id="graficos" className={CARD_TITLE}>
            Gráficos do que está na lista
          </h2>
          <p className={SUBTITLE}>
            Seguem os filtros acima e comparam com {common.filters.year ? "o ano" : "o mês"} de
            antes.
          </p>
        </div>
        <button
          type="button"
          aria-expanded={open}
          onClick={() => setOpen(!open)}
          className={ROW_LINK}
        >
          {open ? "Esconder" : "Ver gráficos"}
        </button>
      </div>
      {open && <Loaded {...common} keep={keep} onPath={onPath} />}
    </section>
  );
}

function Loaded({
  keep,
  onPath,
  ...common
}: Common & { keep: (item: api.FinanceTransaction, ways: Ways) => boolean; onPath: () => void }) {
  const { filters, month } = common;
  const compare = canCompare(filters);
  const load = useCallback(async () => {
    const earlier = monthBefore(month, filters.year);
    // Um de cada vez: a API decifra os textos do período em cada pedido.
    const ways = await whenFree(() => api.listEntryWays(month, filters.year));
    if (!compare) return { before: null, ways: waysById(ways) };
    const old = await whenFree(() => api.listEntryWays(earlier, filters.year));
    const before = await whenFree(() =>
      api.listFinanceTransactions({
        month: earlier,
        account_id: filters.account || undefined,
        category_id: filters.category && filters.category !== "none" ? filters.category : undefined,
        uncategorized: filters.category === "none",
        whole_year: filters.year,
      }),
    );
    return { before, ways: waysById([...ways, ...old]) };
  }, [compare, month, filters.account, filters.category, filters.year]);
  const { state, reload } = useResource(load);
  if (state.kind === "loading")
    return (
      <div role="status" className="bg-mist h-48 animate-pulse rounded-xl">
        <span className="sr-only">Montando os gráficos…</span>
      </div>
    );
  return (
    <>
      {state.kind === "error" && <LoadError message={state.message} onRetry={reload} />}
      <InsightCharts
        {...common}
        before={
          state.kind === "ready"
            ? (state.data.before?.filter((item) => keep(item, state.data.ways)) ?? null)
            : null
        }
        ways={state.kind === "ready" ? state.data.ways : undefined}
        today={todayIso()}
      />
      <button type="button" onClick={onPath} className={`${BTN_LINK} self-start`}>
        Ver o caminho do dinheiro, da renda ao gasto
      </button>
    </>
  );
}

export function InsightCharts({
  items,
  before,
  filters,
  month,
  accounts,
  categories,
  subcategories,
  hidden,
  today,
  ways: paid,
  onFilter,
}: Common & {
  /** O período anterior com os mesmos filtros; nulo = não dá para comparar. */
  before: api.FinanceTransaction[] | null;
  today: string;
  /** A forma de cada um, dos dois períodos. */
  ways?: Ways;
}) {
  const [view, setView] = useState<View>("groups");
  const [picked, setPicked] = useState<GroupBy | null>(null);
  const [side, setSide] = useState<Way | "both" | null>(null);
  const [money, setMoney] = useState<string | null>(null);
  const [all, setAll] = useState(false);

  const currencies = currenciesOf(items);
  const currency = currencies.find((c) => c === money) ?? currencies[0] ?? "BRL";
  const cards = new Set(accounts.filter((a) => a.kind === "credit_card").map((a) => a.id));
  const read = (list: api.FinanceTransaction[]) =>
    piecesOf(
      list.filter((item) => item.currency === currency),
      categories,
      cards,
      filters,
    );
  const cut = cutDay(month, filters.year, today);
  const pieces = read(items);
  // Comparando no período que corre, os dois lados vão até hoje.
  const now = before ? read(untilCut(items, cut, filters.year)) : pieces;
  const old = before ? read(untilCut(before, cut, filters.year)) : [];
  const ways = (["out", "in"] as const).filter((w) => now.some((p) => p.way === w));
  if (ways.length === 0)
    return (
      <p className="text-muted text-sm">
        Nada para somar aqui: transferências e dinheiro guardado não contam como gasto nem renda.
      </p>
    );
  const way = ways.find((w) => w === side) ?? ways[0];
  // Juntos, um salário grande achata os gastos: só quando a pessoa pede.
  const both = view === "time" && side === "both" && ways.length > 1;
  const sides: Way[] = both ? ["in", "out"] : [way];
  const inside = filters.category !== "" && filters.category !== "none";
  const groupings: { value: GroupBy; label: string }[] = [
    inside
      ? { value: "subcategory", label: "Subcategoria" }
      : { value: "category", label: "Categoria" },
    { value: "place", label: way === "out" ? "Loja ou pessoa" : "Quem pagou" },
    { value: "account", label: "Conta" },
    { value: "way", label: "Forma" },
  ];
  const by = groupings.find((g) => g.value === picked)?.value ?? groupings[0].value;
  const lists = {
    category: new Map(categories.map((c) => [c.id, c.name])),
    subcategory: new Map(subcategories.map((s) => [s.id, s.name])),
    account: new Map(accounts.map((a) => [a.id, a.name])),
    way: new Map<string, string>(Object.entries(WAY_LABELS)),
  };
  const nameOf = (kind: GroupBy, id: string | null) =>
    id === null
      ? kind === "subcategory"
        ? "Sem subcategoria"
        : "Sem categoria"
      : ((kind === "place" ? undefined : lists[kind].get(id)) ?? "Apagada");
  const rows = groupRows(now, old, way, by, nameOf, paid);
  const show = (value: string) => formatMoney(value, currency, hidden);
  const [total, last] = [totalOf(now, way), totalOf(old, way)];
  const diff = subtractMoney(total, last);
  const { up, down } = biggestMoves(rows);
  const earlier = monthBefore(month, filters.year);
  const than = filters.year ? earlier.slice(0, 4) : formatMonthLong(earlier);
  const slots = timeline(pieces, month, filters.year);

  const pick = (key: string, label: string) =>
    onFilter(
      by === "category"
        ? { category: key, subcategory: undefined }
        : by === "subcategory"
          ? { subcategory: key }
          : by === "account"
            ? { account: key }
            : by === "way"
              ? { paid: (Object.keys(WAY_LABELS) as api.PaymentWay[]).find((w) => w === key) }
              : { q: label },
    );

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-2">
        <Segmented
          label="Qual gráfico"
          value={view}
          onChange={setView}
          options={[
            { value: "groups", label: "Comparar" },
            { value: "time", label: filters.year ? "Mês a mês" : "Dia a dia" },
          ]}
        />
        {ways.length > 1 && (
          <Segmented
            label="Saídas ou entradas"
            value={both ? "both" : way}
            onChange={setSide}
            options={[
              { value: "out", label: "Gastos" },
              { value: "in", label: "Renda" },
              ...(view === "time" ? [{ value: "both" as const, label: "Os dois" }] : []),
            ]}
          />
        )}
        {currencies.length > 1 && (
          <Segmented
            label="Moeda"
            value={currency}
            onChange={setMoney}
            options={currencies.map((c) => ({ value: c, label: c }))}
          />
        )}
      </div>

      {view === "groups" ? (
        <>
          <div>
            <p className={KPI_LABEL}>{way === "out" ? "Gasto" : "Renda"} do que está na lista</p>
            <p className={KPI_2}>{show(total)}</p>
            {before && (
              <p className="text-muted text-sm">
                {zero(diff)
                  ? `Igual a ${than}`
                  : hidden
                    ? `Em ${than}, ${show(last)}`
                    : `${show(abs(diff))} a ${diff.startsWith("-") ? "menos" : "mais"} que em ${than} (${show(last)})`}
                {cut !== null && ", os dois até o mesmo dia"}.
              </p>
            )}
            {before && !hidden && rows.length > 1 && (up || down) && (
              <p className="text-sm">
                {up && (
                  <>
                    O que mais subiu: <strong className="font-semibold">{up.label}</strong>, +
                    {show(up.diff)}.{" "}
                  </>
                )}
                {down && (
                  <>
                    O que mais caiu: <strong className="font-semibold">{down.label}</strong>, -
                    {show(abs(down.diff))}.
                  </>
                )}
              </p>
            )}
          </div>
          <Segmented
            label="Separar por"
            value={by}
            onChange={(value) => {
              setPicked(value);
              setAll(false);
            }}
            options={groupings}
          />
          {before && !hidden && (
            <p className="text-muted flex flex-wrap gap-x-4 text-xs">
              <Key
                className="bg-series-1"
                label={filters.year ? month.slice(0, 4) : formatMonthLong(month)}
              />
              <Key className="bg-series-2" label={than} />
            </p>
          )}
          <ol className="divide-line divide-y text-sm">
            {(all ? rows : rows.slice(0, TOP)).map((row) => (
              <Row
                key={row.key}
                row={row}
                compare={before !== null}
                hidden={hidden}
                show={show}
                // "Sem subcategoria" não é um filtro da lista.
                onPick={
                  by === "subcategory" && row.key === "none" ? null : () => pick(row.key, row.label)
                }
              />
            ))}
          </ol>
          {rows.length > TOP && (
            <button
              type="button"
              onClick={() => setAll(!all)}
              className={`${ROW_LINK} -ml-3 self-start`}
            >
              {all ? "Ver só os maiores" : `Ver todos (${rows.length})`}
            </button>
          )}
        </>
      ) : (
        <ColumnChart
          ariaLabel={`${both ? "Entrou e saiu" : way === "out" ? "Gasto" : "Renda"} por ${filters.year ? "mês" : "dia"}, no que está na lista`}
          columnName={filters.year ? "Mês" : "Dia"}
          diverging={both}
          hidden={hidden}
          heightClass="h-56"
          series={sides.map((s) => SERIES[s])}
          extraNames={both ? ["Sobrou até aqui"] : []}
          footer={{ total: sides.map((_, i) => i), mean: sides.map((_, i) => i) }}
          formatTick={(value) => formatCompactMoney(value, currency, hidden)}
          columns={slots.map((slot) => ({
            key: slot.key,
            label: filters.year ? formatMonth(slot.key) : String(Number(slot.key.slice(8))),
            title: filters.year ? formatMonthLong(slot.key) : formatDate(slot.key),
            // Num dia só de estorno, a saída é negativa: o desenho fica no zero e o texto diz.
            values: sides.map((s) => Math.max(0, toChartNumber(slot[s]))),
            texts: sides.map((s) => show(slot[s])),
            extras: both ? [show(slot.left)] : [],
          }))}
        />
      )}
      <p className="text-muted text-xs">
        Só a sua parte: fora transferências, dinheiro guardado e o que é de outra pessoa.
      </p>
    </div>
  );
}

const Key = ({ className, label }: { className: string; label: string }) => (
  <span className="flex items-center gap-1.5">
    <span aria-hidden="true" className={`size-2.5 rounded-sm ${className}`} />
    {label}
  </span>
);

function Row({
  row,
  compare,
  hidden,
  show,
  onPick,
}: {
  row: GroupRow;
  compare: boolean;
  hidden: boolean;
  show: (value: string) => string;
  onPick: (() => void) | null;
}) {
  const change = !compare
    ? null
    : zero(row.before)
      ? "não tinha antes"
      : zero(row.diff)
        ? "igual a antes"
        : hidden
          ? `antes ${show(row.before)}`
          : `${row.diff.startsWith("-") ? "-" : "+"}${show(abs(row.diff))} · antes ${show(row.before)}`;
  return (
    <li className="flex flex-col gap-1 py-2">
      <div className="flex items-start justify-between gap-3">
        <span className="min-w-0">
          {onPick ? (
            <button type="button" onClick={onPick} className={`${BTN_LINK} text-left break-words`}>
              <span className="sr-only">Filtrar por </span>
              {row.label}
            </button>
          ) : (
            <span className="break-words">{row.label}</span>
          )}
          {row.count > 0 && (
            <span className="text-muted block">{count(row.count, "lançamento")}</span>
          )}
        </span>
        <span className="shrink-0 text-right tabular-nums">
          <span className="font-medium">{show(row.now)}</span>
          {change && <span className="text-muted block">{change}</span>}
        </span>
      </div>
      {!hidden && (
        <div aria-hidden="true" className="flex flex-col gap-0.5">
          <div className="bg-series-1 h-2 rounded-r" style={{ width: `${row.width}%` }} />
          {compare && (
            <div className="bg-series-2 h-2 rounded-r" style={{ width: `${row.widthBefore}%` }} />
          )}
        </div>
      )}
    </li>
  );
}
