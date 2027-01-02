"use client";

import Link from "next/link";

import { ColumnChart } from "@/components/charts/column-chart";
import { StatRow } from "@/components/charts/stat-row";
import { SignedMoney } from "@/components/finance";
import type * as api from "@/lib/api";
import { cashflowStats } from "@/lib/chart-stats";
import { subtractMoney, toCents } from "@/lib/decimal";
import { currentMonth, moneyPositions, monthResult, nextDueDate, shiftMonth } from "@/lib/finance";
import { todayIso } from "@/lib/forms";
import { closedMonths, formatRate, savingsRate } from "@/lib/insights";
import {
  formatCompactMoney,
  formatDate,
  formatMoney,
  formatMonth,
  formatMonthLong,
  toChartNumber,
  type CurrencyCode,
} from "@/lib/format";
import { count } from "@/lib/plural";
import { CARD, TILE } from "./ui";

/**
 * O mês em Finanças em poucos números: quanto há nas contas, quanto os cartões devem e
 * o que sobrou (receitas − gastos, sem transferências). Usado no Resumo de Finanças e
 * na Visão geral; uma linha por moeda (real e dólar nunca se somam).
 */
export function MonthNumbers({
  summary,
  hidden,
  compact = false,
}: {
  summary: api.FinanceSummary;
  hidden: boolean;
  /** Na Visão geral: só a moeda principal, em linhas (rótulo e valor), sem o detalhe de
   * receitas e gastos. */
  compact?: boolean;
}) {
  const positions = moneyPositions(summary.accounts);
  const shown = compact ? positions.slice(0, 1) : positions;
  return (
    <div className="flex flex-col gap-3">
      {compact && <CardDueDates accounts={summary.accounts} hidden={hidden} />}
      {shown.map((position) => {
        const { month, result } = shownResult(summary, position.currency);
        return (
          <dl
            key={position.currency}
            className={
              compact
                ? "divide-line flex flex-col divide-y"
                : "grid gap-3 sm:grid-cols-[repeat(auto-fit,minmax(14rem,1fr))]"
            }
          >
            <Tile
              compact={compact}
              label={positions.length > 1 ? `Em contas (${position.currency})` : "Em contas"}
            >
              {formatMoney(position.cash, position.currency, hidden)}
            </Tile>
            {position.cardsState && (
              <Tile
                compact={compact}
                label={
                  position.cardsState.kind === "credit"
                    ? "Crédito nos cartões"
                    : "Faturas de cartão"
                }
                hint={
                  compact
                    ? undefined
                    : position.cardsState.kind === "credit"
                      ? "pago a mais nos cartões"
                      : "saldo devedor dos cartões"
                }
              >
                {formatMoney(position.cardsState.amount, position.currency, hidden)}
              </Tile>
            )}
            {result && (
              <Tile
                compact={compact}
                label={
                  month !== summary.month
                    ? `Sobrou em ${formatMonthLong(month)}`
                    : month === currentMonth()
                      ? "Sobrou até hoje"
                      : "Sobrou no mês"
                }
                hint={
                  compact
                    ? undefined
                    : `${savedText(result, position.currency, hidden, month === currentMonth())}${month === summary.month ? "" : " · este mês ainda não tem lançamento"}`
                }
              >
                <SignedMoney
                  amount={result.net}
                  currency={position.currency}
                  hidden={hidden}
                  gainLabel="sobrou"
                  lossLabel="faltou"
                />
              </Tile>
            )}
          </dl>
        );
      })}
    </div>
  );
}

function Tile({
  label,
  hint,
  compact,
  children,
}: {
  label: string;
  hint?: string;
  compact: boolean;
  children: React.ReactNode;
}) {
  if (compact) {
    return (
      <div className="flex items-baseline justify-between gap-3 py-2 first:pt-0 last:pb-0">
        <dt className="text-muted text-sm">{label}</dt>
        <dd className="font-semibold whitespace-nowrap tabular-nums">{children}</dd>
      </div>
    );
  }
  return (
    <div className={TILE}>
      <dt className="text-muted text-sm">{label}</dt>
      <dd className="text-xl font-semibold tabular-nums">{children}</dd>
      {hint && <dd className="text-muted text-xs tabular-nums">{hint}</dd>}
    </div>
  );
}

/**
 * O que entrou nos cartões sem categoria e ficou fora das somas do mês: pode ser estorno ou o
 * pagamento da fatura, e só a pessoa sabe qual. No Resumo de Finanças e no Fechamento.
 */
export function CardCreditsNote({
  credits,
  hidden,
}: {
  credits: api.FinanceSummary["card_credits"];
  hidden: boolean;
}) {
  if (credits.length === 0) return null;
  const amounts = credits.map((c) => formatMoney(c.total, c.currency, hidden)).join(" e ");
  const items = credits.reduce((total, c) => total + c.count, 0);
  return (
    <p className="bg-mist rounded-2xl p-4 text-sm">
      Fora da conta: {amounts} que entraram no cartão sem categoria ({count(items, "lançamento")}).
      Se for estorno, escolha a categoria da compra e ele abate o gasto. Se for o pagamento da
      fatura, pode deixar assim: as compras já contaram.{" "}
      <Link
        href="/financas?aba=lancamentos"
        className="text-brand font-medium underline-offset-2 hover:underline print:hidden"
      >
        Ver lançamentos
      </Link>
    </p>
  );
}

/**
 * Receitas acima da linha e gastos abaixo, nos 6 meses até o escolhido (skill dataviz:
 * uma escala, legenda, dica no hover/foco e tabela para leitor de tela).
 */
export function FlowChart({
  trend,
  closed,
  month,
  currency,
  hidden,
}: {
  trend: api.FinanceSummary["trend"];
  /** Os 12 meses fechados antes de `month`: as médias usam só eles. */
  closed: api.FinanceSummary["closed"];
  month: string;
  currency: CurrencyCode;
  hidden: boolean;
}) {
  const months = trend.filter((f) => f.currency === currency);
  if (months.length === 0) return null;
  // As médias são dos 12 meses fechados (a mesma base da reserva e da Visão geral).
  const stats = cashflowStats(closedMonths(closed, currency, month));
  const base = stats ? count(stats.months, "mês fechado", "meses fechados") : "";
  const money = (value: string) => formatMoney(value, currency, hidden);
  // Oculto, nem o desenho aparece: a altura das barras contaria se o gasto passou da receita.
  const chart = hidden ? (
    <p className="text-muted py-6 text-center text-sm">
      Gráfico escondido junto com os valores. Toque no olho no topo (&quot;Mostrar valores&quot;)
      para ver.
    </p>
  ) : null;
  return (
    <section aria-labelledby={`fin-flow-${currency}`} className={CARD}>
      <div>
        <h2 id={`fin-flow-${currency}`} className="font-display text-lg font-semibold">
          Receitas e gastos nos últimos 6 meses{currency === "BRL" ? "" : ` (${currency})`}
        </h2>
        <p className="text-muted text-sm">
          Receitas acima da linha, gastos abaixo. Transferências entre suas contas e o gasto
          &quot;Para terceiros&quot; não contam.
        </p>
      </div>
      {chart === null && stats && (
        <StatRow
          stats={[
            { label: "Receita média", value: money(stats.income), note: base },
            { label: "Gasto médio", value: money(stats.expense), note: base },
            { label: "Sobra média", value: money(stats.net), note: "receita menos gasto" },
            {
              label: "Meses no azul",
              value: `${stats.positive} de ${stats.months}`,
              note: "entrou mais do que saiu",
            },
          ]}
        />
      )}
      {chart ?? (
        <ColumnChart
          extraNames={["Sobrou"]}
          footer={{
            total: [0, 1, 2],
            mean: [0, 1, 2],
            unit: ["mês fechado", "meses fechados"],
            counts: (c) => c.values.some((value) => value > 0) && c.key < month,
          }}
          ariaLabel={`Receitas e gastos por mês, em ${currency === "BRL" ? "reais" : "dólares"}`}
          diverging
          heightClass="h-48"
          series={[
            { name: "Receitas", colorClass: "bg-series-1" },
            { name: "Gastos", colorClass: "bg-series-2" },
          ]}
          formatTick={(value) => formatCompactMoney(value, currency, hidden)}
          columns={months.map((m) => ({
            key: m.month,
            label: formatMonth(m.month),
            title: formatMonthLong(m.month),
            values: [toChartNumber(m.income), Math.max(0, toChartNumber(m.expense))],
            texts: [money(m.income), money(m.expense)],
            extras: [money(subtractMoney(m.income, m.expense))],
          }))}
        />
      )}
    </section>
  );
}

/**
 * "entrou R$ X · saiu R$ Y · guardou Z%" (a taxa de poupança do mês). Sem receita, sem
 * taxa; gastou mais do que entrou, "gastou Z% a mais do que entrou". Com o mês em curso
 * também não há taxa: ela só vale com o mês fechado.
 */
/**
 * O resultado do mês; no mês em curso ainda sem receita nem gasto (os primeiros dias), o do mês
 * passado, o último fechado: "Sobrou R$ 0,00" não diz nada.
 */
function shownResult(summary: api.FinanceSummary, currency: CurrencyCode) {
  const empty = (flow: ReturnType<typeof monthResult>) =>
    !flow || [flow.income, flow.expense].every((value) => toCents(value) === BigInt(0));
  const result = monthResult(summary.trend, summary.month, currency);
  const before = shiftMonth(summary.month, -1);
  const last = monthResult(summary.trend, before, currency);
  return summary.month === currentMonth() && empty(result) && !empty(last)
    ? { month: before, result: last }
    : { month: summary.month, result };
}

function savedText(
  result: { income: string; expense: string; net: string },
  currency: CurrencyCode,
  hidden: boolean,
  running: boolean,
): string {
  const base = `entrou ${formatMoney(result.income, currency, hidden)} · saiu ${formatMoney(result.expense, currency, hidden)}`;
  const rate = running ? null : savingsRate([{ month: "", currency, ...result }]);
  if (rate === null) return base;
  return rate.startsWith("-")
    ? `${base} · gastou ${formatRate(rate.slice(1), hidden)} a mais do que entrou`
    : `${base} · guardou ${formatRate(rate, hidden)}`;
}

/**
 * Cartões com dívida e dia de vencimento: quando vence o próximo e quanto o cartão deve
 * hoje (o saldo, não só a fatura que vence), com o atalho para a aba Cartões.
 */
function CardDueDates({ accounts, hidden }: { accounts: api.FinanceAccount[]; hidden: boolean }) {
  const today = todayIso();
  const due = accounts
    .filter(
      (a) => a.kind === "credit_card" && !a.archived && a.due_day && a.balance.startsWith("-"),
    )
    .map((a) => ({ card: a, on: nextDueDate(today, a.due_day as number) }))
    .sort((a, b) => a.on.localeCompare(b.on))
    .slice(0, 3);
  if (due.length === 0) return null;
  return (
    <ul className="bg-mist flex flex-col gap-1 rounded-xl p-3 text-sm">
      {due.map(({ card, on }) => (
        <li key={card.id} className="flex flex-wrap justify-between gap-x-3">
          <Link href="/financas?aba=cartoes" className="text-brand font-medium hover:underline">
            {card.name} vence em {formatDate(on)}
          </Link>
          <span className="tabular-nums">
            devendo {formatMoney(card.balance.slice(1), card.currency, hidden)}
          </span>
        </li>
      ))}
    </ul>
  );
}
