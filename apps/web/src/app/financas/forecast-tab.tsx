"use client";

import { useCallback, useState } from "react";

import { ColumnChart } from "@/components/charts/column-chart";
import { StatRow } from "@/components/charts/stat-row";
import { LoadError } from "@/components/load-error";
import { FIELD, LABEL, PRIMARY } from "@/components/trade-form";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { budgetStats } from "@/lib/chart-stats";
import {
  budgetComparison,
  forecastMonthStatus,
  projectionMonthTotals,
  recurrenceText,
  type FinanceCategory,
} from "@/lib/finance";
import {
  formatCompactMoney,
  formatMoney,
  formatMonth,
  formatMonthLong,
  toChartNumber,
} from "@/lib/format";
import { DECIMAL_HINT, parseDecimalInput } from "@/lib/forms";
import { count, pick } from "@/lib/plural";

import { RecurringSuggestions } from "./suggestions";
import { CARD } from "@/components/ui";

const MONTH_RE = /^\d{4}-(0[1-9]|1[0-2])$/;
// Os intervalos mais comuns; "outro" abre um campo de 1 a 60 meses.
const REPEATS: { value: string; label: string }[] = [
  { value: "1", label: "Todo mês" },
  { value: "2", label: "A cada 2 meses" },
  { value: "3", label: "A cada 3 meses" },
  { value: "6", label: "A cada 6 meses" },
  { value: "12", label: "Todo ano" },
  { value: "24", label: "A cada 2 anos" },
  { value: "other", label: "Outro intervalo" },
  { value: "once", label: "Só uma vez" },
];

type Loaded = { projection: api.ForecastProjection; forecasts: api.Forecast[] };

/**
 * Previsão de gastos (Finanças F3b): o que está previsto para o mês, com o que já se
 * realizou (um gasto da mesma categoria até 30% diferente) ou cobriu (um recorrente do
 * mês, mesma regra), os próximos 12 meses (previsto, recorrentes e parcelas dos cartões,
 * comparados com o orçamento) e o cadastro das previsões ("a cada N meses" ou "só uma
 * vez"). Em reais.
 */
export function ForecastTab({
  month,
  categories,
  accounts,
  hidden,
  suggested,
  onSuggestionsChanged,
}: {
  month: string;
  categories: FinanceCategory[];
  accounts: api.FinanceAccount[];
  hidden: boolean;
  /** Gastos que voltam (carregados uma vez em Finanças, não a cada mês). */
  suggested: api.RecurringSuggestion[];
  onSuggestionsChanged: () => Promise<void>;
}) {
  const load = useCallback(async (): Promise<Loaded> => {
    const [projection, forecasts] = await Promise.all([
      api.getForecastProjection(month),
      api.listForecasts(),
    ]);
    return { projection, forecasts };
  }, [month]);
  const data = useResource(load);
  const [editing, setEditing] = useState<string | null>(null);
  // Muda a cada previsão nova: o formulário de "Nova previsão" volta vazio.
  const [created, setCreated] = useState(0);
  // O que um gasto que voltou a criar (recorrente ou previsão): a linha sai da lista.
  const [notice, setNotice] = useState<string | null>(null);
  const names = new Map(categories.map((c) => [c.id, c.name]));
  const expense = categories.filter((c) => c.kind === "expense");

  if (data.state.kind === "loading") {
    return (
      <div role="status" className="bg-surface h-48 animate-pulse rounded-2xl">
        <span className="sr-only">Carregando a previsão…</span>
      </div>
    );
  }
  if (data.state.kind === "error") {
    return <LoadError message={data.state.message} onRetry={data.reload} />;
  }
  const { projection, forecasts } = data.state.data;
  const label = (id: string | null) =>
    id === null ? "Sem categoria" : (names.get(id) ?? "Categoria");
  const saved = async () => {
    setEditing(null);
    await data.reload();
  };

  return (
    <div className="flex flex-col gap-6">
      <MonthOccurrences
        month={month}
        occurrences={projection.occurrences}
        label={label}
        hidden={hidden}
      />
      <YearAhead months={projection.months} balance={projection.balance} hidden={hidden} />

      <section aria-labelledby="previsoes-lista" className="flex flex-col gap-3">
        <h2 id="previsoes-lista" className="font-display text-lg font-semibold">
          Gastos previstos
        </h2>
        {forecasts.length === 0 ? (
          <p className="text-muted text-sm">
            Nenhuma previsão ainda. Cadastre os gastos que voltam (aluguel, gás a cada 2 meses, IPVA
            todo ano) ou um gasto único (matrícula, viagem).
          </p>
        ) : (
          <ul className="bg-surface divide-line divide-y rounded-2xl">
            {forecasts.map((item) => (
              <li key={item.id} className="flex flex-col gap-2 px-4 py-3">
                <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
                  <span className="font-medium">{item.name}</span>
                  <span className="text-sm tabular-nums">
                    {formatMoney(item.amount, "BRL", hidden)}
                  </span>
                </div>
                <div className="text-muted flex flex-wrap items-center justify-between gap-2 text-sm">
                  <span>
                    {label(item.category_id)} · {recurrenceText(item)}
                    {item.next ? ` · próxima em ${formatMonthLong(item.next)}` : " · já terminou"}
                  </span>
                  {hidden ? (
                    <span className="text-xs">Mostre os valores para editar</span>
                  ) : (
                    <button
                      type="button"
                      aria-expanded={editing === item.id}
                      onClick={() => setEditing(editing === item.id ? null : item.id)}
                      className="text-brand font-medium hover:underline"
                    >
                      Ajustar
                    </button>
                  )}
                </div>
                {editing === item.id && !hidden && (
                  <ForecastForm current={item} categories={expense} month={month} onSaved={saved} />
                )}
              </li>
            ))}
          </ul>
        )}
      </section>

      <p role="status" className="text-muted text-sm empty:hidden">
        {notice ?? ""}
      </p>
      <RecurringSuggestions
        items={suggested}
        categories={categories}
        accounts={accounts}
        hidden={hidden}
        onAccepted={async (message) => {
          // Limpa antes e escreve depois: a mesma frase de novo também é anunciada.
          setNotice(null);
          await Promise.all([data.reload(), onSuggestionsChanged()]);
          setNotice(message);
        }}
      />

      {!hidden && expense.length > 0 && (
        <section aria-labelledby="nova-previsao" className="flex flex-col gap-3">
          <h2 id="nova-previsao" className="font-display text-lg font-semibold">
            Nova previsão
          </h2>
          <ForecastForm
            key={created}
            current={null}
            categories={expense}
            month={month}
            onSaved={async () => {
              setCreated((value) => value + 1);
              await saved();
            }}
          />
        </section>
      )}
    </div>
  );
}

function MonthOccurrences({
  month,
  occurrences,
  label,
  hidden,
}: {
  month: string;
  occurrences: api.ForecastOccurrence[];
  label: (id: string) => string;
  hidden: boolean;
}) {
  const status = forecastMonthStatus(occurrences);
  return (
    <section aria-labelledby="previsto-mes" className="flex flex-col gap-3">
      <div>
        <h2 id="previsto-mes" className="font-display text-lg font-semibold">
          Previsto para {formatMonthLong(month)}
        </h2>
        <p className="text-muted text-sm">
          Um gasto da mesma categoria no mês, com valor até 30% diferente, conta como realizado. Um
          recorrente do mesmo jeito cobre a previsão: ela deixa de contar naquele mês, para o gasto
          não entrar em dobro.
        </p>
      </div>
      {occurrences.length === 0 ? (
        <p className="text-muted text-sm">Nada previsto para este mês.</p>
      ) : (
        <>
          <p className="text-sm">
            {status.realized} de {status.total} {pick(status.realized, "realizada", "realizadas")}
            {status.covered > 0 &&
              ` · ${count(status.covered, "coberta", "cobertas")} por recorrente`}
            {status.open > 0 && ` · em aberto: ${formatMoney(status.openAmount, "BRL", hidden)}`}
          </p>
          <ul className="bg-surface divide-line divide-y rounded-2xl">
            {occurrences.map((o) => (
              <li
                key={o.forecast_id}
                className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1 px-4 py-3 text-sm"
              >
                <span>
                  <span className="font-medium">{o.name}</span>
                  <span className="text-muted"> · {label(o.category_id)}</span>
                </span>
                <span className="tabular-nums">
                  {o.realized === null && o.covered_by !== null ? (
                    <>
                      <span className="text-muted">
                        Coberta pelo recorrente «{o.covered_by}» ·{" "}
                      </span>
                      <span className="text-muted">{formatMoney(o.amount, "BRL", hidden)}</span>
                    </>
                  ) : o.realized === null ? (
                    <>
                      <span className="text-muted">Em aberto · </span>
                      {formatMoney(o.amount, "BRL", hidden)}
                    </>
                  ) : (
                    <>
                      <span className="text-gain font-medium">✓ Realizado · </span>
                      {formatMoney(o.realized, "BRL", hidden)}
                      <span className="text-muted">
                        {" "}
                        (previsto {formatMoney(o.amount, "BRL", hidden)})
                      </span>
                    </>
                  )}
                </span>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}

function YearAhead({
  months,
  balance,
  hidden,
}: {
  months: api.ProjectionMonth[];
  balance: api.BalanceProjection | null;
  hidden: boolean;
}) {
  const rows = months.map((m) => {
    const { planned, total } = projectionMonthTotals(m);
    // O orçamento só cobre as categorias que têm um: compara com o previsto delas.
    const { hasBudget, room, over } = budgetComparison(m);
    return { ...m, planned, total, hasBudget, room, over };
  });
  const empty = balance === null && rows.every((r) => r.total === "0.00");
  const stats = budgetStats(rows);
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  return (
    <section aria-labelledby="proximos-12" className={CARD}>
      <div>
        <h2 id="proximos-12" className="font-display text-lg font-semibold">
          Próximos 12 meses
        </h2>
        <p className="text-muted text-sm">
          Gastos previstos, gastos recorrentes e as parcelas que ainda vêm nos cartões, mês a mês,
          com o orçamento de cada mês.
        </p>
      </div>
      {empty ? (
        <p className="text-muted py-6 text-center text-sm">
          Nada previsto, recorrente nem parcelado para os próximos 12 meses.
        </p>
      ) : hidden ? (
        // Oculto, nem o desenho: a altura das colunas contaria os valores.
        <p className="text-muted py-6 text-center text-sm">
          Gráfico escondido junto com os valores. Toque no olho no topo (&quot;Mostrar
          valores&quot;) para ver.
        </p>
      ) : (
        <>
          {stats && (
            <StatRow
              stats={[
                { label: "Total em 12 meses", value: money(stats.total) },
                { label: "Média por mês", value: money(stats.average) },
                {
                  label: "Mês mais pesado",
                  value: money(stats.heaviest.amount),
                  note: formatMonthLong(stats.heaviest.key),
                },
                {
                  label: "Acima do orçamento",
                  value:
                    stats.withBudget === 0
                      ? "Sem orçamento"
                      : `${stats.over} de ${stats.withBudget}`,
                  note: stats.withBudget === 0 ? "defina um para comparar" : "meses com orçamento",
                },
              ]}
            />
          )}
          <ColumnChart
            extraNames={["Total do mês", "Previsto com orçamento", "Folga no orçamento"]}
            ariaLabel="Gastos previstos, recorrentes e parcelas por mês, com o orçamento, em reais"
            stacked
            heightClass="h-48"
            series={[
              { name: "Previsto e recorrentes", colorClass: "bg-series-1" },
              { name: "Parcelas", colorClass: "bg-series-2" },
              { name: "Orçamento", colorClass: "bg-ink", kind: "mark" },
            ]}
            markers={rows.map((r) => (r.hasBudget ? toChartNumber(r.budget) : null))}
            formatTick={(value) => formatCompactMoney(value, "BRL", hidden)}
            columns={rows.map((r) => ({
              key: r.month,
              label: formatMonth(r.month),
              title: formatMonthLong(r.month),
              values: [toChartNumber(r.planned), toChartNumber(r.installments)],
              texts: [
                formatMoney(r.planned, "BRL", hidden),
                formatMoney(r.installments, "BRL", hidden),
                r.hasBudget ? formatMoney(r.budget, "BRL", hidden) : "sem orçamento",
              ],
              extras: [
                money(r.total),
                r.hasBudget ? money(r.budgeted) : "—",
                r.hasBudget ? money(r.room) : "—",
              ],
            }))}
          />
        </>
      )}
      {balance && <BalanceSummary balance={balance} months={months} hidden={hidden} />}
      {!empty && (
        <div
          // Rola de lado em tela estreita: recebe foco para rolar pelo teclado (axe).
          tabIndex={0}
          role="region"
          aria-label="Tabela dos próximos 12 meses"
          className="focus-visible:outline-brand -mx-4 overflow-x-auto rounded-lg px-4 focus-visible:outline-2"
        >
          <table
            className={`w-full ${balance ? "min-w-[48rem]" : "min-w-[40rem]"} text-sm tabular-nums`}
          >
            <caption className="sr-only">Próximos 12 meses, em reais</caption>
            <thead className="text-muted text-left text-xs">
              <tr>
                <th scope="col" className="py-1.5 pr-3 font-medium">
                  Mês
                </th>
                <th scope="col" className="py-1.5 pr-3 text-right font-medium">
                  Previsto
                </th>
                <th scope="col" className="py-1.5 pr-3 text-right font-medium">
                  Recorrentes
                </th>
                <th scope="col" className="py-1.5 pr-3 text-right font-medium">
                  Parcelas
                </th>
                <th scope="col" className="py-1.5 pr-3 text-right font-medium">
                  Total
                </th>
                <th scope="col" className="py-1.5 text-right font-medium">
                  Orçamento
                </th>
                {balance && (
                  <th scope="col" className="py-1.5 pl-3 text-right font-medium">
                    Saldo no fim
                  </th>
                )}
              </tr>
            </thead>
            <tbody className="divide-line divide-y">
              {rows.map((r, index) => (
                <tr key={r.month}>
                  <th scope="row" className="py-1.5 pr-3 text-left font-normal">
                    {formatMonth(r.month)}
                  </th>
                  <td className="py-1.5 pr-3 text-right">
                    {formatMoney(r.forecast, "BRL", hidden)}
                  </td>
                  <td className="py-1.5 pr-3 text-right">
                    {formatMoney(r.recurring, "BRL", hidden)}
                  </td>
                  <td className="py-1.5 pr-3 text-right">
                    {formatMoney(r.installments, "BRL", hidden)}
                  </td>
                  <td className="py-1.5 pr-3 text-right font-medium">
                    {formatMoney(r.total, "BRL", hidden)}
                  </td>
                  <td className="py-1.5 text-right">
                    {r.hasBudget ? formatMoney(r.budget, "BRL", hidden) : "—"}
                    {r.over && !hidden && (
                      <span className="text-loss block text-xs font-medium">▲ previsto acima</span>
                    )}
                  </td>
                  {balance && (
                    <td className="py-1.5 pl-3 text-right">
                      <BalanceCell value={balance.balances[index]} hidden={hidden} />
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {!empty && !hidden && stats !== null && stats.withBudget > 0 && (
        <p className="text-muted text-xs">
          &ldquo;Previsto acima&rdquo; compara o orçamento do mês com o previsto só das categorias
          que têm orçamento; as outras ficam de fora dessa conta, mas contam no total.
        </p>
      )}
    </section>
  );
}

function BalanceCell({ value, hidden }: { value: string | undefined; hidden: boolean }) {
  if (value === undefined) return <>—</>;
  const negative = value.startsWith("-");
  return (
    <span className={negative && !hidden ? "text-loss font-medium" : ""}>
      {negative && !hidden ? "▼ " : ""}
      {formatMoney(value, "BRL", hidden)}
    </span>
  );
}

/**
 * O saldo projetado em palavras: de onde parte, as médias usadas e onde termina, ou o
 * primeiro mês em que fica negativo (oculto, só a explicação, sem valores nem aviso).
 */
function BalanceSummary({
  balance,
  months,
  hidden,
}: {
  balance: api.BalanceProjection;
  months: api.ProjectionMonth[];
  hidden: boolean;
}) {
  const negative = balance.balances.findIndex((b) => b.startsWith("-"));
  const last = balance.balances.length - 1;
  const lastMonth = months[last]?.month;
  return (
    <div className="bg-mist flex flex-col gap-1 rounded-xl p-3 text-sm">
      <p>
        Saldo projetado: parte de {formatMoney(balance.start, "BRL", hidden)} nas contas hoje, soma
        a receita média ({formatMoney(balance.income, "BRL", hidden)}) e tira, a cada mês, o maior
        entre o gasto médio ({formatMoney(balance.expense, "BRL", hidden)}) e o que já está previsto
        (previsões, recorrentes e parcelas). Médias dos últimos {balance.months_used}{" "}
        {balance.months_used === 1 ? "mês fechado" : "meses fechados"}.
      </p>
      {!hidden &&
        (negative >= 0 && months[negative] ? (
          <p className="text-loss font-medium">
            ▼ Fica negativo em {formatMonthLong(months[negative].month)}:{" "}
            {formatMoney(balance.balances[negative], "BRL", hidden)}.
          </p>
        ) : (
          lastMonth && (
            <p className="font-medium">
              Termina {formatMonthLong(lastMonth)} com{" "}
              {formatMoney(balance.balances[last], "BRL", hidden)}.
            </p>
          )
        ))}
    </div>
  );
}

function repeatOf(every: number | null): string {
  if (every === null) return "once";
  return REPEATS.some((r) => r.value === String(every)) ? String(every) : "other";
}

function ForecastForm({
  current,
  categories,
  month,
  onSaved,
}: {
  current: api.Forecast | null;
  categories: FinanceCategory[];
  month: string;
  onSaved: () => Promise<void>;
}) {
  const [name, setName] = useState(current?.name ?? "");
  const [category, setCategory] = useState(current?.category_id ?? categories[0]?.id ?? "");
  const [amount, setAmount] = useState(current?.amount.replace(".", ",") ?? "");
  const [repeat, setRepeat] = useState(repeatOf(current?.every_months ?? 1));
  const [custom, setCustom] = useState(String(current?.every_months ?? 4));
  const [start, setStart] = useState(current?.start ?? month);
  const [end, setEnd] = useState(current?.end ?? "");
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const prefix = current ? `prev-${current.id}` : "prev-nova";

  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    setMessage(null);
    try {
      await action();
      await onSaved();
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Não deu certo.");
    } finally {
      setBusy(false);
    }
  }

  function save(event: React.FormEvent) {
    event.preventDefault();
    const value = parseDecimalInput(amount, 2);
    if (!name.trim()) {
      setMessage("Dê um nome à previsão (ex.: IPVA).");
      return;
    }
    if (value === null || value.startsWith("-") || /^0(\.0+)?$/.test(value)) {
      setMessage(`Informe o valor previsto (${DECIMAL_HINT}).`);
      return;
    }
    if (!MONTH_RE.test(start)) {
      setMessage("Informe o mês no formato AAAA-MM.");
      return;
    }
    const every = repeat === "once" ? null : repeat === "other" ? Number(custom) : Number(repeat);
    if (every !== null && !(Number.isInteger(every) && every >= 1 && every <= 60)) {
      setMessage("O intervalo vai de 1 a 60 meses.");
      return;
    }
    const last = every === null || !end ? null : end;
    if (last !== null && (!MONTH_RE.test(last) || last < start)) {
      setMessage("O último mês vem depois do primeiro (AAAA-MM).");
      return;
    }
    const body: api.ForecastInput = {
      name: name.trim(),
      category_id: category,
      amount: value,
      start,
      every_months: every,
      end: last,
    };
    void run(() => (current ? api.updateForecast(current.id, body) : api.createForecast(body)));
  }

  return (
    <form
      onSubmit={save}
      aria-label={current ? `Previsão ${current.name}` : "Nova previsão"}
      className="bg-mist flex flex-wrap items-end gap-3 rounded-xl p-3"
      noValidate
    >
      <label className={`${LABEL} min-w-40 flex-1`}>
        Nome
        <input
          value={name}
          maxLength={80}
          onChange={(e) => setName(e.target.value)}
          className={FIELD}
          placeholder="Ex.: IPVA, gás, matrícula"
        />
      </label>
      <label className={LABEL}>
        Categoria
        <select value={category} onChange={(e) => setCategory(e.target.value)} className={FIELD}>
          {categories.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>
      </label>
      <label className={LABEL}>
        Valor (R$)
        <input
          inputMode="decimal"
          value={amount}
          onChange={(e) => setAmount(e.target.value)}
          className={`${FIELD} w-32`}
        />
      </label>
      <label className={LABEL}>
        Repete
        <select value={repeat} onChange={(e) => setRepeat(e.target.value)} className={FIELD}>
          {REPEATS.map((r) => (
            <option key={r.value} value={r.value}>
              {r.label}
            </option>
          ))}
        </select>
      </label>
      {repeat === "other" && (
        <label className={LABEL}>
          A cada (meses)
          <input
            inputMode="numeric"
            value={custom}
            onChange={(e) => setCustom(e.target.value)}
            className={`${FIELD} w-24`}
          />
        </label>
      )}
      <label className={LABEL}>
        {repeat === "once" ? "Mês" : "Primeiro mês"}
        <input
          type="month"
          value={start}
          onChange={(e) => setStart(e.target.value)}
          className={`${FIELD} w-40`}
        />
      </label>
      {repeat !== "once" && (
        <label className={LABEL}>
          Último mês (opcional)
          <input
            type="month"
            value={end}
            onChange={(e) => setEnd(e.target.value)}
            className={`${FIELD} w-40`}
          />
        </label>
      )}
      <button type="submit" disabled={busy} className={PRIMARY}>
        {current ? "Salvar" : "Adicionar previsão"}
      </button>
      {current && (
        <button
          type="button"
          disabled={busy}
          onClick={() => void run(() => api.deleteForecast(current.id))}
          className="text-loss text-sm font-medium hover:underline"
        >
          Remover previsão
        </button>
      )}
      <p id={`${prefix}-erro`} role="alert" className="text-loss basis-full text-sm empty:hidden">
        {message ?? ""}
      </p>
    </form>
  );
}
