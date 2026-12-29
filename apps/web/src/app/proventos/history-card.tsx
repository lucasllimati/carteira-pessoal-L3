"use client";

import { useMemo, useState } from "react";

import { KIND_LABEL } from "@/components/income-form";
import { usePortfolio } from "@/components/portfolio-provider";
import { Segmented } from "@/components/segmented";
import { TableDownload } from "@/components/table-download";
import { CARD, CARD_TITLE, CHIP, FIELD, LABEL, SUBTITLE } from "@/components/ui";
import type { AssetClass, IncomeAnnounced, IncomeKind, IncomeOverview } from "@/lib/api";
import { CLASS_LABEL } from "@/lib/classes";
import { todayIso } from "@/lib/forms";
import {
  type CurrencyCode,
  formatDate,
  formatMoney,
  formatMonthLong,
  formatPercent,
  formatPerUnit,
  formatQuantity,
  formatShare,
  toChartNumber,
} from "@/lib/format";
import {
  announcedPayments,
  type HistoryBy,
  type HistoryFilters,
  type HistoryPayment,
  type HistoryProjection,
  type HistoryRow,
  type HistoryScope,
  type HistoryTable,
  incomeEvolution,
  incomeHistory,
  projectedIncome,
} from "@/lib/income-history";
import { basisText, type ProjectionMode } from "@/lib/income-projection";
import { yearOverYear } from "@/lib/income-yield";
import { count } from "@/lib/plural";
import type { Column } from "@/lib/table-csv";

import { EventualTag } from "./eventual-tag";
import { EvolutionPanel } from "./evolution-panel";
import { LastPaymentsPanel } from "./last-payments-panel";

const MONTHS = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"];
const SCOPES: { value: HistoryScope; label: string }[] = [
  { value: "received", label: "Recebidos" },
  { value: "forecast", label: "Previstos" },
  { value: "all", label: "Os dois" },
];
const MODES: { value: ProjectionMode; label: string }[] = [
  { value: "normal", label: "Normal" },
  { value: "low", label: "Pessimista" },
];
const ROWS: { value: HistoryBy; label: string }[] = [
  { value: "year", label: "Ano" },
  { value: "ticker", label: "Ativo" },
  { value: "class", label: "Classe" },
  { value: "kind", label: "Tipo" },
];
const ROW_HEAD: Record<HistoryBy, string> = {
  year: "Ano",
  ticker: "Ativo",
  class: "Classe",
  kind: "Tipo",
};
const START: HistoryFilters = {
  scope: "received",
  by: "year",
  year: "all",
  ticker: null,
  classKey: null,
  kind: null,
};
const longMonth = (key: string) => formatMonthLong(`2000-${key}`).split(" ")[0];
const monthName = (key: string) => MONTHS[Number(key) - 1] ?? key;

/**
 * Histórico mês a mês dos proventos: a tabela (ano, ativo, classe ou tipo por mês), a
 * evolução contra o mês e o ano anteriores e o resumo dos últimos pagamentos. Os filtros do
 * topo valem para os três.
 */
export function HistoryCard({
  events,
  announced,
  outlook,
  tickers,
  currency,
  hidden,
  today = todayIso(),
}: {
  events: IncomeOverview["events"];
  /** Anúncios da B3 (em reais) ainda não gravados. */
  announced: IncomeAnnounced[];
  /** O que falta neste mês e os próximos 12. */
  outlook: IncomeOverview["outlook"];
  tickers: IncomeOverview["tickers"];
  currency: CurrencyCode;
  hidden: boolean;
  today?: string;
}) {
  const { data: portfolio } = usePortfolio();
  const [filters, setFilters] = useState(START);
  const [mode, setMode] = useState<ProjectionMode>("normal");
  const change = (patch: Partial<HistoryFilters>) => setFilters((old) => ({ ...old, ...patch }));

  const { payments, projections } = useMemo(() => {
    const main = new Map(tickers.flatMap((t) => (t.parts ?? []).map((p) => [p.ticker, t.ticker])));
    const classes = new Map<string, string>();
    for (const p of portfolio?.positions ?? []) classes.set(p.ticker, p.asset_class);
    for (const t of tickers) if (t.class_key) classes.set(t.ticker, t.class_key);
    const mainOf = (ticker: string) => main.get(ticker) ?? ticker;
    const classOf = (ticker: string) => classes.get(ticker) ?? "outros";
    const payments = [
      ...events
        .filter((e) => e.currency === currency)
        .map((e): HistoryPayment => {
          const ticker = mainOf(e.ticker);
          return {
            day: e.pay_date,
            ticker,
            kind: e.kind,
            classKey: classOf(ticker),
            amount: e.amount,
            perUnit: ticker === e.ticker ? e.per_unit : null,
          };
        }),
      ...announcedPayments(announced, mainOf, classOf),
    ];
    return { payments, projections: projectedIncome(outlook, mode, mainOf, classOf) };
  }, [events, announced, outlook, mode, tickers, currency, portfolio?.positions]);

  const names = new Map((portfolio?.custom_classes ?? []).map((c) => [c.id, c.name]));
  const className = (key: string) =>
    names.get(key) ?? CLASS_LABEL[key as AssetClass] ?? "Classe apagada";
  const unique = (values: string[]) => [...new Set(values)];
  const tickerOptions = unique(payments.map((p) => p.ticker)).sort();
  const classKeys = unique(payments.map((p) => p.classKey)).sort((a, b) =>
    className(a).localeCompare(className(b)),
  );
  const kinds = unique(payments.map((p) => p.kind)) as IncomeKind[];
  const years = unique([
    ...payments.map((p) => p.day.slice(0, 4)),
    ...(filters.scope === "received" ? [] : projections.map((p) => p.month.slice(0, 4))),
  ])
    .sort()
    .reverse();

  // Trocar a moeda no topo pode deixar um filtro sem opção: ele deixa de valer.
  const keep = <T extends string>(value: T | null, options: readonly string[]) =>
    value !== null && options.includes(value) ? value : null;
  const valid: HistoryFilters = {
    ...filters,
    ticker: keep(filters.ticker, tickerOptions),
    classKey: keep(filters.classKey, classKeys),
    kind: keep(filters.kind, kinds),
    year: keep(filters.year, years) ?? "all",
  };
  const table = incomeHistory(payments, projections, valid, today);
  const wanted = payments.filter(
    (p) =>
      (valid.ticker === null || p.ticker === valid.ticker) &&
      (valid.classKey === null || p.classKey === valid.classKey) &&
      (valid.kind === null || p.kind === valid.kind),
  );
  const chosen = [valid.ticker, valid.classKey, valid.kind].filter((v) => v !== null).length;
  const label = (key: string) =>
    valid.by === "class"
      ? className(key)
      : valid.by === "kind"
        ? KIND_LABEL[key as IncomeKind]
        : key;

  return (
    <section aria-labelledby="historico" className={CARD}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id="historico" className={CARD_TITLE}>
            Histórico mês a mês
          </h2>
          <p className={`${SUBTITLE} mt-1`}>
            Toque num mês para ver o que caiu nele. Os filtros valem para a tabela, a evolução e os
            últimos proventos.
          </p>
        </div>
        <TableDownload
          hidden={hidden}
          screen="proventos-mes-a-mes"
          what="o histórico mês a mês"
          columns={csvColumns(table, valid.by, label)}
          rows={[...table.rows, table.footer]}
        />
      </div>

      <div className="flex flex-wrap items-end gap-3">
        <Choice label="Mostrar">
          <Segmented
            label="Recebidos ou previstos"
            options={SCOPES}
            value={valid.scope}
            onChange={(scope) => change({ scope })}
          />
        </Choice>
        <Choice label="Uma linha por">
          <Segmented
            label="O que vai em cada linha"
            options={ROWS}
            value={valid.by}
            onChange={(by) => change({ by })}
          />
        </Choice>
        {valid.scope !== "received" && (
          <Choice label="Projeção">
            <Segmented
              label="Projeção normal ou pessimista"
              options={MODES}
              value={mode}
              onChange={setMode}
            />
          </Choice>
        )}
      </div>
      <div className="grid grid-cols-2 gap-3 sm:flex sm:flex-wrap sm:items-end">
        {valid.by !== "year" && (
          <Pick
            label="Ano"
            all="Todos"
            value={valid.year === "all" ? null : valid.year}
            options={years.map((year) => [year, year])}
            onChange={(year) => change({ year: year ?? "all" })}
          />
        )}
        <Pick
          label="Ativo"
          all="Todos"
          value={valid.ticker}
          options={tickerOptions.map((ticker) => [ticker, ticker])}
          onChange={(ticker) => change({ ticker })}
        />
        <Pick
          label="Classe"
          all="Todas"
          value={valid.classKey}
          options={classKeys.map((key) => [key, className(key)])}
          onChange={(classKey) => change({ classKey })}
        />
        <Pick
          label="Tipo"
          all="Todos"
          value={valid.kind}
          options={kinds.map((kind) => [kind, KIND_LABEL[kind]])}
          onChange={(kind) => change({ kind: kind as IncomeKind | null })}
        />
        {chosen > 0 && (
          <button
            type="button"
            className={CHIP}
            onClick={() => change({ ticker: null, classKey: null, kind: null })}
          >
            Limpar {count(chosen, "filtro")}
          </button>
        )}
      </div>

      {valid.scope !== "received" && (
        <p className="text-muted text-sm">
          {valid.by === "kind" || valid.kind !== null
            ? "Por tipo, só aparece o que já foi lançado ou anunciado: a projeção junta dividendo e JCP."
            : mode === "low"
              ? "Pessimista: o menor valor por cota dos últimos 3 anos, só nos meses em que o ativo costuma pagar, vezes as suas cotas de hoje."
              : "Normal: o que cada ativo pagou por cota no mesmo mês do último ano, vezes as suas cotas de hoje."}{" "}
          Quando o valor é anunciado ou cai na conta, ele toma o lugar da projeção.
        </p>
      )}

      {table.rows.length === 0 ? (
        <p className="text-muted text-sm">
          {valid.scope === "forecast"
            ? "Nada previsto com esses filtros."
            : "Nenhum provento com esses filtros."}
        </p>
      ) : (
        <Grid
          // Outra tabela: o mês aberto era da anterior.
          key={JSON.stringify([valid, currency, mode])}
          table={table}
          by={valid.by}
          mode={mode}
          yearChanges={
            valid.by === "year" && valid.scope !== "forecast"
              ? yearOverYear(
                  wanted
                    .filter((p) => p.day <= today)
                    .map((p) => ({ month: p.day.slice(0, 7), amount: p.amount })),
                  today,
                )
              : null
          }
          label={label}
          currency={currency}
          hidden={hidden}
        />
      )}
      {table.stats && <Highlights stats={table.stats} currency={currency} hidden={hidden} />}

      <EvolutionPanel
        evolution={incomeEvolution(wanted, today)}
        currency={currency}
        hidden={hidden}
      />
      <LastPaymentsPanel payments={wanted} currency={currency} hidden={hidden} today={today} />
    </section>
  );
}

function Choice({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-1.5 text-sm font-medium">
      <span aria-hidden="true">{label}</span>
      {children}
    </div>
  );
}

function Pick({
  label,
  all,
  value,
  options,
  onChange,
}: {
  label: string;
  all: string;
  value: string | null;
  options: (readonly [string, string])[];
  onChange: (value: string | null) => void;
}) {
  return (
    <label className={LABEL}>
      {label}
      <select
        value={value ?? ""}
        onChange={(e) => onChange(e.target.value || null)}
        className={FIELD}
      >
        <option value="">{all}</option>
        {options.map(([key, name]) => (
          <option key={key} value={key}>
            {name}
          </option>
        ))}
      </select>
    </label>
  );
}

function csvColumns(
  table: HistoryTable,
  by: HistoryBy,
  label: (key: string) => string,
): Column<HistoryRow>[] {
  return [
    { label: ROW_HEAD[by], of: (r) => (r.key === "total" ? "Total" : label(r.key)) },
    ...table.columns.map((column, i): Column<HistoryRow> => ({
      label: monthName(column),
      kind: "number",
      of: (r) => r.cells[i]?.amount ?? "0.00",
    })),
    { label: "Total", kind: "number", of: (r) => r.total },
    { label: "Dos quais previstos", kind: "number", of: (r) => r.forecast },
    { label: "Média por mês", kind: "number", of: (r) => r.average },
    { label: "Parte do total (%)", kind: "number", of: (r) => r.share },
  ];
}

const HEAD = "px-1 py-2 text-right font-medium whitespace-nowrap";
const NUMBER = "py-2.5 pl-2 text-right text-sm tabular-nums whitespace-nowrap";
const STICKY = "bg-surface sticky left-0 z-10 py-2.5 pr-2 text-left";

function Grid({
  table,
  by,
  mode,
  yearChanges,
  label,
  currency,
  hidden,
}: {
  table: HistoryTable;
  by: HistoryBy;
  mode: ProjectionMode;
  yearChanges: ReturnType<typeof yearOverYear> | null;
  label: (key: string) => string;
  currency: CurrencyCode;
  hidden: boolean;
}) {
  const [open, setOpen] = useState<{ row: string; column: number } | null>(null);
  const money = (value: string) => formatMoney(value, currency, hidden);
  const bare = (value: string) => money(value).replace(/^R\$\s?|^US\$\s?/, "");
  const peak = Math.max(
    0,
    ...table.rows.flatMap((r) => r.cells.map((c) => (c ? toChartNumber(c.amount) : 0))),
  );
  // Um tom só, do claro ao escuro; o número está escrito, então a cor nunca é a única pista.
  const tint = (amount: string) =>
    hidden || peak === 0
      ? undefined
      : {
          background: `color-mix(in oklab, var(--series-1) ${Math.round(8 + (toChartNumber(amount) / peak) * 30)}%, transparent)`,
        };
  const shown = open
    ? [...table.rows, table.footer].find((r) => r.key === open.row)?.cells[open.column]
    : null;
  const title = (row: string, column: number) =>
    `${row === "total" ? "Total" : label(row)}, ${monthName(table.columns[column])}`;
  const hasForecast = table.footer.forecast !== "0.00";
  const hasEventual = table.footer.cells.some((c) => c !== null && c.eventual !== "0.00");

  const line = (row: HistoryRow, footer = false) => {
    const change = yearChanges?.get(row.key);
    return (
      <tr key={row.key} className={footer ? "border-line border-t-2 font-semibold" : undefined}>
        <th scope="row" className={`${STICKY} font-semibold whitespace-nowrap`}>
          {footer ? "Total" : label(row.key)}
        </th>
        {row.cells.map((cell, i) => (
          <td key={table.columns[i]} className="p-0.5 text-right text-xs tabular-nums">
            {cell === null ? (
              <span className="text-muted px-1">–</span>
            ) : (
              <button
                type="button"
                aria-expanded={open?.row === row.key && open.column === i}
                aria-label={`${title(row.key, i)}: ${money(cell.amount)}${cell.forecast === "0.00" ? "" : `, ${money(cell.forecast)} previstos`}${cell.eventual === "0.00" ? "" : `, mais ${money(cell.eventual)} eventuais`}`}
                onClick={() =>
                  setOpen(
                    open?.row === row.key && open.column === i ? null : { row: row.key, column: i },
                  )
                }
                style={footer ? undefined : tint(cell.amount)}
                className={`text-ink focus-visible:outline-brand hover:ring-muted min-h-9 w-full rounded px-1 text-right hover:ring-1 focus-visible:outline-2 ${
                  cell.forecast === "0.00" ? "" : "outline-muted outline-1 outline-dashed"
                }`}
              >
                {bare(cell.amount)}
                {cell.eventual !== "0.00" && <span aria-hidden="true">*</span>}
              </button>
            )}
          </td>
        ))}
        <td className={`${NUMBER} font-semibold`}>
          {bare(row.total)}
          {row.forecast !== "0.00" && row.forecast !== row.total && (
            <span className="text-muted block text-xs font-normal">
              {bare(row.forecast)} previstos
            </span>
          )}
        </td>
        <td className={NUMBER}>{row.average === null ? "–" : bare(row.average)}</td>
        <td className={NUMBER}>{row.share === null ? "–" : formatShare(row.share, hidden)}</td>
        {yearChanges && (
          <td className={`${NUMBER} text-xs`}>
            {change?.change ? (
              <>
                <Change value={change.change} hidden={hidden} />
                {change.through !== null && (
                  <span className="text-muted block font-normal">
                    até {MONTHS[change.through - 1]}
                  </span>
                )}
              </>
            ) : (
              <span className="text-muted">–</span>
            )}
          </td>
        )}
      </tr>
    );
  };

  return (
    <div className="flex flex-col gap-3">
      <div
        tabIndex={0}
        role="region"
        aria-label="Histórico de proventos mês a mês (role para os lados)"
        className="focus-visible:outline-brand -mx-1 max-h-[32rem] overflow-auto rounded-lg px-1 focus-visible:outline-2"
      >
        <table
          className="w-full text-sm"
          style={{ minWidth: `${table.columns.length * 3.4 + 19}rem` }}
        >
          <thead className="text-muted text-xs">
            <tr>
              <th scope="col" className={`${STICKY} font-medium`}>
                {ROW_HEAD[by]}
              </th>
              {table.columns.map((column) => (
                <th key={column} scope="col" className={HEAD}>
                  {monthName(column)}
                </th>
              ))}
              <th scope="col" className={`${HEAD} pl-2`}>
                Total
              </th>
              <th scope="col" className={`${HEAD} pl-2`}>
                Média/mês
              </th>
              <th scope="col" className={`${HEAD} pl-2`}>
                Parte
              </th>
              {yearChanges && (
                <th scope="col" className={`${HEAD} pl-2`}>
                  × ano anterior
                </th>
              )}
            </tr>
          </thead>
          <tbody className="divide-line divide-y">
            {table.rows.map((row) => line(row))}
            {table.rows.length > 1 && line(table.footer, true)}
            {table.monthAverages && table.rows.length > 1 && (
              <tr>
                <th
                  scope="row"
                  className={`${STICKY} text-muted text-xs font-medium whitespace-nowrap`}
                >
                  Média do mês
                </th>
                {table.monthAverages.map((amount, i) => (
                  <td
                    key={table.columns[i]}
                    className="text-muted px-1.5 py-2.5 text-right text-xs tabular-nums"
                  >
                    {amount === null ? "–" : bare(amount)}
                  </td>
                ))}
                <td colSpan={yearChanges ? 4 : 3} />
              </tr>
            )}
          </tbody>
        </table>
      </div>
      <p className="text-muted text-xs">
        Quanto mais escuro, maior o valor. A média por mês conta só o que já caiu, nos meses
        fechados desde o primeiro provento, inclusive os meses sem nenhum.
        {hasForecast &&
          " Tracejado: tem valor que ainda não caiu, e pode mudar. Toque no mês para ver cada ativo."}
        {hasEventual && " Com * há um pagamento eventual, fora do padrão, que não entra na soma."}
      </p>
      {open && shown && (
        <div role="status" className="bg-mist flex flex-col gap-2 rounded-xl p-4 text-sm">
          <div className="flex items-center justify-between gap-3">
            <p className="font-semibold">
              {title(open.row, open.column)}: {money(shown.amount)}
            </p>
            <button type="button" className={CHIP} onClick={() => setOpen(null)}>
              Fechar
            </button>
          </div>
          <ul className="flex max-h-64 flex-col gap-1 overflow-y-auto">
            {[...shown.payments]
              .sort((a, b) => a.day.localeCompare(b.day) || a.ticker.localeCompare(b.ticker))
              .map((p, i) => (
                <li key={i} className="flex justify-between gap-3 tabular-nums">
                  <span>
                    {formatDate(p.day)} · <strong>{p.ticker}</strong> {KIND_LABEL[p.kind]}
                  </span>
                  <span>{money(p.amount)}</span>
                </li>
              ))}
            {shown.projections.map((p, i) => (
              <ProjectionLine key={i} projection={p} mode={mode} money={money} hidden={hidden} />
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

/** A projeção de um ativo num mês, com a conta por extenso. O eventual vem à parte. */
function ProjectionLine({
  projection: { month, asset, amount, eventual },
  mode,
  money,
  hidden,
}: {
  projection: HistoryProjection;
  mode: ProjectionMode;
  money: (value: string) => string;
  hidden: boolean;
}) {
  const paid = asset.per_share;
  const why = basisText(month, asset, mode);
  const unit = (value: string) => formatPerUnit(value, asset.currency, hidden);
  const shares = `${formatQuantity(asset.quantity, hidden)} cotas`;
  return (
    <>
      {amount !== "0.00" && (
        <li className="flex justify-between gap-3 tabular-nums">
          <span>
            <strong>{asset.ticker}</strong> Projeção
            {paid && (
              <span className="text-muted block text-xs">
                {shares} × {unit(mode === "low" ? paid.low : paid.normal)}: {why}
              </span>
            )}
          </span>
          <span>{money(amount)}</span>
        </li>
      )}
      {eventual !== "0.00" && (
        <li className="flex justify-between gap-3 tabular-nums">
          <span>
            <strong>{asset.ticker}</strong> <EventualTag />
            {paid && (
              <span className="text-muted block text-xs">
                {shares} × {unit(paid.eventual)}, fora da soma: {basisText(month, asset, "normal")}
              </span>
            )}
          </span>
          <span className="text-muted">{money(eventual)}</span>
        </li>
      )}
    </>
  );
}

/** Variação com seta, sinal e cor; "–" sem base. */
export function Change({ value, hidden }: { value: string | null; hidden: boolean }) {
  if (value === null) return <span className="text-muted">–</span>;
  const [down, flat] = [value.startsWith("-"), Number(value) === 0];
  return (
    <span className={hidden || flat ? "" : down ? "text-loss" : "text-gain"}>
      {!hidden && !flat && <span aria-hidden="true">{down ? "▼ " : "▲ "}</span>}
      {formatPercent(value, hidden)}
    </span>
  );
}

function Highlights({
  stats,
  currency,
  hidden,
}: {
  stats: NonNullable<HistoryTable["stats"]>;
  currency: CurrencyCode;
  hidden: boolean;
}) {
  const money = (value: string) => formatMoney(value, currency, hidden);
  return (
    <ul className="text-muted flex flex-wrap gap-x-5 gap-y-1 text-sm">
      <li>
        Melhor mês:{" "}
        <strong className="text-ink">
          {formatMonthLong(stats.best.month)}, {money(stats.best.amount)}
        </strong>
      </li>
      {stats.strongest && stats.weakest && (
        <li>
          Em média, {longMonth(stats.strongest.month)} é o mês que mais paga (
          {money(stats.strongest.amount)}) e {longMonth(stats.weakest.month)} o que menos paga (
          {money(stats.weakest.amount)})
        </li>
      )}
      {stats.closedMonths > 0 && (
        <li>
          {stats.withoutIncome === 0
            ? `Nenhum mês sem provento em ${stats.closedMonths}`
            : `${count(stats.withoutIncome, "mês", "meses")} sem provento em ${stats.closedMonths}`}
        </li>
      )}
    </ul>
  );
}
