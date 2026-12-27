"use client";

import { useCallback } from "react";

import { LoadError } from "@/components/load-error";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { calendarWeeks, type FinanceCategory } from "@/lib/finance";
import {
  formatCompactMoney,
  formatDate,
  formatMoney,
  formatMonth,
  toChartNumber,
} from "@/lib/format";
import { CARD } from "@/components/ui";

import type { OpenEntries } from "./finance-view";

const WEEKDAYS = [
  ["D", "domingo"],
  ["S", "segunda"],
  ["T", "terça"],
  ["Q", "quarta"],
  ["Q", "quinta"],
  ["S", "sexta"],
  ["S", "sábado"],
] as const;

/** Tom de uma célula pelo tamanho do valor (um só matiz, do claro ao forte; dataviz). */
export function heat(value: string, max: number, hidden: boolean): React.CSSProperties | undefined {
  const amount = toChartNumber(value);
  if (hidden || max <= 0 || amount <= 0) return undefined;
  return {
    background: `color-mix(in oklab, var(--series-2) ${Math.round(8 + (amount / max) * 30)}%, transparent)`,
  };
}

function compact(value: string, hidden: boolean): string {
  return hidden ? "•••" : formatCompactMoney(toChartNumber(value), "BRL", false);
}

// No calendário, só o número ("250", "3 mil"): "R$" não cabe no dia em 360 px, e a seção
// já diz que é em reais. O leitor de tela ouve o valor com a moeda.
const DAY_NUMBER = new Intl.NumberFormat("pt-BR", {
  notation: "compact",
  maximumFractionDigits: 1,
});
// Abaixo de mil, sem centavos: "640", não "640,3".
const SMALL_DAY = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 0 });

function dayNumber(amount: number): string {
  // O espaço comum deixa "2,1 mil" quebrar em duas linhas no dia estreito do celular.
  const format = amount >= 999.5 ? DAY_NUMBER : SMALL_DAY;
  return format.format(amount).replace(/\u00a0/g, " ");
}

export function dayAmount(value: string, hidden: boolean) {
  if (hidden) return "•••";
  return (
    <>
      <span aria-hidden="true">{dayNumber(toChartNumber(value))}</span>
      <span className="sr-only">{formatMoney(value, "BRL", false)}</span>
    </>
  );
}

/**
 * Calendário de gastos do mês: quanto saiu em cada dia (o tom acompanha o valor) e o que
 * entrou, em reais. É uma tabela (dias da semana nas colunas), lida em ordem pelo leitor
 * de tela. Oculto: sem valores e sem tons.
 */
export function MonthCalendar({
  month,
  hidden,
  onEntries,
}: {
  month: string;
  hidden: boolean;
  onEntries: OpenEntries;
}) {
  const load = useCallback(() => api.getMonthDays(month), [month]);
  const days = useResource(load);
  if (days.state.kind === "loading") {
    return (
      <div role="status" className="bg-surface h-56 animate-pulse rounded-2xl">
        <span className="sr-only">Carregando o calendário…</span>
      </div>
    );
  }
  if (days.state.kind === "error") {
    return <LoadError message={days.state.message} onRetry={days.reload} />;
  }
  const weeks = calendarWeeks(month, days.state.data);
  const max = Math.max(0, ...days.state.data.map((d) => toChartNumber(d.expense)));
  return (
    <section aria-labelledby="fin-calendar" className={CARD}>
      <div>
        <h2 id="fin-calendar" className="font-display text-lg font-semibold">
          Calendário de gastos
        </h2>
        <p className="text-muted text-sm">
          Quanto saiu em cada dia (quanto mais forte, mais gasto) e o que entrou. Em reais, sem
          transferências. Toque num dia para ver os lançamentos.
        </p>
      </div>
      {days.state.data.length === 0 ? (
        <p className="text-muted py-4 text-center text-sm">Nenhum movimento neste mês.</p>
      ) : (
        <table className="w-full table-fixed border-separate border-spacing-0.5 text-xs">
          <caption className="sr-only">Gastos e receitas por dia</caption>
          <thead>
            <tr>
              {WEEKDAYS.map(([short, long], i) => (
                <th key={i} scope="col" className="text-muted py-1 font-medium">
                  <abbr title={long} className="no-underline">
                    {short}
                  </abbr>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {weeks.map((week, w) => (
              <tr key={w}>
                {week.map((cell, i) =>
                  cell === null ? (
                    <td key={i} />
                  ) : (
                    <td
                      key={i}
                      style={heat(cell.expense, max, hidden)}
                      className="border-line relative h-14 rounded-md border p-1 align-top"
                    >
                      {/* Sobre o âmbar dos dias de mais gasto, o cinza não tem contraste (3,85:1). */}
                      <span
                        className={`block ${heat(cell.expense, max, hidden) ? "text-ink" : "text-muted"}`}
                      >
                        <span className="sr-only">{formatDate(cell.iso)}: </span>
                        <span aria-hidden="true">{cell.day}</span>
                      </span>
                      {cell.expense !== "0.00" && (
                        <span className="block leading-tight font-medium tabular-nums">
                          <span className="sr-only">saiu </span>
                          {dayAmount(cell.expense, hidden)}
                        </span>
                      )}
                      {cell.income !== "0.00" && (
                        <span className="block leading-tight tabular-nums">
                          <span aria-hidden="true">+</span>
                          <span className="sr-only">entrou </span>
                          {dayAmount(cell.income, hidden)}
                        </span>
                      )}
                      {(cell.expense !== "0.00" || cell.income !== "0.00") && (
                        <button
                          type="button"
                          aria-label={`Ver os lançamentos de ${formatDate(cell.iso)}`}
                          onClick={() => onEntries({ day: cell.iso })}
                          className="hover:border-muted focus-visible:outline-brand absolute inset-0 rounded-md border border-transparent focus-visible:outline-2"
                        />
                      )}
                    </td>
                  ),
                )}
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

/**
 * Gasto por categoria nos 12 meses até o escolhido: uma linha por categoria (da que mais
 * gastou para a que menos), um tom por célula pelo valor e a média dos meses com gasto.
 * Rola de lado em tela estreita (região com foco). Oculto: sem valores e sem tons.
 */
export function SpendingHistory({
  month,
  categories,
  incomplete,
  hidden,
  onEntries,
}: {
  month: string;
  categories: FinanceCategory[];
  /** Meses em que pode faltar extrato: marcados no cabeçalho. */
  incomplete: api.IncompleteMonth[];
  hidden: boolean;
  onEntries: OpenEntries;
}) {
  const marked = new Set(incomplete.map((m) => m.month));
  const load = useCallback(() => api.getSpendingHistory(month), [month]);
  const history = useResource(load);
  const names = new Map(categories.map((c) => [c.id, c.name]));
  if (history.state.kind === "loading") {
    return (
      <div role="status" className="bg-surface h-56 animate-pulse rounded-2xl">
        <span className="sr-only">Carregando os gastos por mês…</span>
      </div>
    );
  }
  if (history.state.kind === "error") {
    return <LoadError message={history.state.message} onRetry={history.reload} />;
  }
  // Do mês mais recente para o mais antigo: no celular a tabela abre no que importa.
  const raw = history.state.data;
  const order = raw.months.map((_, i) => i).reverse();
  const data = {
    months: order.map((i) => raw.months[i]),
    rows: raw.rows.map((r) => ({ ...r, values: order.map((i) => r.values[i]) })),
  };
  const max = Math.max(0, ...data.rows.flatMap((r) => r.values.map(toChartNumber)));
  return (
    <section aria-labelledby="fin-history" className={CARD}>
      <div>
        <h2 id="fin-history" className="font-display text-lg font-semibold">
          Gastos por categoria, mês a mês
        </h2>
        <p className="text-muted text-sm">
          Os últimos 12 meses, do mais recente para o mais antigo, em reais (estornos descontados).
          A média conta só os meses já fechados com algum gasto.
          {marked.size > 0 && " O * marca o mês em que pode faltar extrato."}
        </p>
      </div>
      {data.rows.length === 0 ? (
        <p className="text-muted py-4 text-center text-sm">Nenhum gasto nos últimos 12 meses.</p>
      ) : (
        <div
          tabIndex={0}
          role="region"
          aria-label="Tabela de gastos por categoria e mês"
          className="focus-visible:outline-brand relative -mx-4 overflow-x-auto rounded-lg px-4 focus-visible:outline-2"
        >
          <table className="w-full min-w-[56rem] border-separate border-spacing-0.5 text-xs tabular-nums">
            <caption className="sr-only">Gastos por categoria e mês, em reais</caption>
            <thead className="text-muted">
              <tr>
                <th
                  scope="col"
                  className="bg-surface sticky left-0 py-1 pr-2 text-left font-medium"
                >
                  Categoria
                </th>
                {data.months.map((m) => (
                  <th key={m} scope="col" className="py-1 text-right font-medium">
                    {formatMonth(m)}
                    {marked.has(m) && (
                      <>
                        <span aria-hidden>*</span>
                        <span className="sr-only"> (pode faltar extrato)</span>
                      </>
                    )}
                  </th>
                ))}
                <th scope="col" className="py-1 pl-2 text-right font-medium">
                  Média
                </th>
              </tr>
            </thead>
            <tbody>
              {data.rows.map((row) => (
                <tr key={row.category_id ?? "none"}>
                  <th
                    scope="row"
                    className="bg-surface sticky left-0 py-1 pr-2 text-left font-medium whitespace-nowrap"
                  >
                    {row.category_id === null
                      ? "Sem categoria"
                      : (names.get(row.category_id) ?? "Categoria")}
                  </th>
                  {row.values.map((value, i) => (
                    <td
                      key={data.months[i]}
                      style={heat(value, max, hidden)}
                      className="rounded px-1 py-1 text-right"
                    >
                      {value === "0.00" ? (
                        <span className="text-muted">—</span>
                      ) : (
                        <button
                          type="button"
                          onClick={() =>
                            onEntries({
                              month: data.months[i],
                              category: row.category_id ?? "none",
                              way: row.category_id === null ? "out" : undefined,
                            })
                          }
                          className="focus-visible:outline-brand rounded hover:underline focus-visible:outline-2"
                        >
                          {compact(value, hidden)}
                          <span className="sr-only">: ver os lançamentos</span>
                        </button>
                      )}
                    </td>
                  ))}
                  <td className="py-1 pl-2 text-right font-medium">
                    {row.average === "0.00" ? "—" : formatMoney(row.average, "BRL", hidden)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
