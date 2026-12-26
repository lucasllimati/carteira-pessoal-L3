"use client";

import { useCallback, useState } from "react";

import { CardCreditsNote, FlowChart, MonthNumbers } from "@/components/finance-month";
import { LoadError } from "@/components/load-error";
import { Story } from "@/components/story";
import { PRIMARY } from "@/components/trade-form";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import {
  balanceGap,
  barsTotal,
  categoryBars,
  currentMonth,
  owedSpending,
  uncategorizedShare,
  institutionLabel,
  type CategoryBar,
  type FinanceCategory,
} from "@/lib/finance";
import { formatDate, formatMoney, type CurrencyCode } from "@/lib/format";
import { activeMonths, averageIncome, closedMonths } from "@/lib/insights";
import { count } from "@/lib/plural";
import { workTime } from "@/lib/work-hours";

import { financeStory } from "@/lib/screen-stories";

import { DailyAllowanceCard } from "./daily-allowance";
import type { TabName } from "./finance-view";
import { FirstSteps } from "./first-steps";
import { MonthCalendar, SpendingHistory } from "./history";
import { IncompleteMonths } from "./incomplete-months";
import { UnusualSpending } from "./unusual-spending";
import { useWorkHours, WorkHoursOption } from "./work-hours";
import { BTN_SECONDARY, CARD } from "@/components/ui";

export function SummaryTab({
  month,
  categories,
  hidden,
  onChanged,
  onOpen,
}: {
  month: string;
  categories: FinanceCategory[];
  hidden: boolean;
  onChanged: () => Promise<void>;
  onOpen: (tab: TabName) => void;
}) {
  const load = useCallback(() => api.getFinanceSummary(month), [month]);
  const summary = useResource(load);
  const [hours, setHours] = useWorkHours();

  if (summary.state.kind === "loading") {
    return (
      <div key="carregando" role="status" className="bg-surface h-dvh animate-pulse rounded-2xl">
        <span className="sr-only">Carregando o resumo…</span>
      </div>
    );
  }
  if (summary.state.kind === "error") {
    return <LoadError message={summary.state.message} onRetry={summary.reload} />;
  }
  const data = summary.state.data;
  const active = data.accounts.filter((a) => !a.archived);
  if (active.length === 0) {
    return (
      <section className={`${CARD} items-start`}>
        <h2 className="font-display text-lg font-semibold">Comece por uma conta</h2>
        <p className="text-muted max-w-prose text-sm">
          Cadastre a conta do banco (ou o dinheiro na carteira) com o saldo de um dia. Depois
          importe o extrato OFX ou lance os gastos à mão.
        </p>
        <button type="button" onClick={() => onOpen("accounts")} className={PRIMARY}>
          Cadastrar conta
        </button>
      </section>
    );
  }
  const currencies = [...new Set(active.map((a) => a.currency))] as CurrencyCode[];
  const closed = closedMonths(data.closed, "BRL", month);
  const income = averageIncome(closed);

  return (
    <div className="flex flex-col gap-6">
      <FirstSteps
        month={month}
        entries={data.accounts.reduce((total, a) => total + a.transactions, 0)}
        categorized={data.totals.some((t) => t.category_id !== null)}
        onOpen={onOpen}
      />

      <Story text={financeStory(data, categories, currentMonth(), hidden)} />

      <section aria-label="O mês em números">
        <MonthNumbers summary={data} hidden={hidden} />
      </section>

      {month === currentMonth() && currencies.includes("BRL") && (
        <DailyAllowanceCard
          summary={data}
          categories={categories}
          hidden={hidden}
          onEntries={() => onOpen("transactions")}
        />
      )}

      <UnusualSpending month={month} categories={categories} hidden={hidden} />

      <LooseIncomeNote
        totals={data.totals}
        hidden={hidden}
        onReconcile={() => onOpen("reconcile")}
      />

      <CardCreditsNote credits={data.card_credits} hidden={hidden} />

      {data.owed !== "0.00" && (
        <section aria-labelledby="fin-owed" className="bg-surface rounded-2xl p-5 sm:p-6">
          <h2 id="fin-owed" className="text-muted text-sm">
            Te devem
          </h2>
          <p className="text-xl font-semibold tabular-nums">
            {formatMoney(data.owed, "BRL", hidden)}
          </p>
          <p className="text-muted text-xs">
            Saldo de &quot;Para terceiros (a receber)&quot; desde o começo: o que você pagou por
            alguém menos o que já devolveram.
          </p>
        </section>
      )}

      <section aria-labelledby="fin-accounts" className="flex flex-col gap-3">
        <h2 id="fin-accounts" className="font-display text-lg font-semibold">
          Contas
        </h2>
        <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {active.map((account) => {
            const gap = balanceGap(account.balance, account.bank_balance);
            return (
              <li key={account.id} className="bg-surface rounded-2xl p-5 sm:p-6">
                <p className="text-muted text-sm">
                  {institutionLabel(account.institution)}
                  {account.last4 ? ` · final ${account.last4}` : ""}
                </p>
                <p className="font-semibold">{account.name}</p>
                <p className="mt-1 text-xl font-semibold tabular-nums">
                  {formatMoney(account.balance, account.currency, hidden)}
                </p>
                {gap && account.bank_balance && (
                  <p className="text-muted mt-1 text-xs">
                    O banco informou {formatMoney(account.bank_balance, account.currency, hidden)}
                    {account.bank_balance_date
                      ? ` em ${formatDate(account.bank_balance_date)}`
                      : ""}
                    : diferença de {formatMoney(gap, account.currency, hidden)}. Confira o saldo
                    inicial ou lançamentos faltando.
                  </p>
                )}
              </li>
            );
          })}
        </ul>
      </section>

      {data.transfer_suggestions > 0 && <Transfers hidden={hidden} onChanged={onChanged} />}

      <IncompleteMonths months={data.incomplete} />

      {currencies.map((currency) => (
        <FlowChart
          key={currency}
          trend={data.trend}
          closed={data.closed}
          month={data.month}
          currency={currency}
          hidden={hidden}
        />
      ))}

      {currencies.map((currency) => (
        <div key={currency} className="grid gap-6 lg:grid-cols-2">
          <Bars
            title={currencies.length > 1 ? `Gastos do mês (${currency})` : "Gastos do mês"}
            bars={categoryBars(data.totals, categories, "expense", currency)}
            currency={currency}
            hidden={hidden}
            empty="Nenhum gasto neste mês."
            owed={owedSpending(data.totals, categories, currency)}
            uncategorized={uncategorizedShare(
              categoryBars(data.totals, categories, "expense", currency),
            )}
            time={
              currency === "BRL" && income !== null && hours !== null
                ? (value) => workTime(value, income, hours)
                : undefined
            }
            footer={
              currency === "BRL" &&
              income !== null && (
                <WorkHoursOption
                  hours={hours}
                  income={income}
                  months={activeMonths(closed)}
                  hidden={hidden}
                  onChange={setHours}
                />
              )
            }
          />
          <Bars
            title={currencies.length > 1 ? `Receitas do mês (${currency})` : "Receitas do mês"}
            bars={categoryBars(data.totals, categories, "income", currency)}
            currency={currency}
            hidden={hidden}
            empty="Nenhuma receita neste mês."
          />
        </div>
      ))}

      <MonthCalendar month={month} hidden={hidden} />
      <SpendingHistory
        month={month}
        categories={categories}
        incomplete={data.incomplete}
        hidden={hidden}
      />
    </div>
  );
}

function Bars({
  title,
  bars,
  currency,
  hidden,
  empty,
  owed = null,
  uncategorized = null,
  time,
  footer,
}: {
  title: string;
  bars: CategoryBar[];
  currency: CurrencyCode;
  hidden: boolean;
  empty: string;
  /** O que a pessoa pagou por outras pessoas no mês: fica fora das barras e do total. */
  owed?: string | null;
  /** % dos gastos sem categoria (só nos gastos; null = tudo classificado). */
  uncategorized?: number | null;
  /** O valor em horas de trabalho (ideia B8), quando a pessoa liga. */
  time?: (value: string) => string | null;
  footer?: React.ReactNode;
}) {
  return (
    <section className={CARD}>
      <div className="flex items-baseline justify-between gap-3">
        <h2 className="font-display text-lg font-semibold">{title}</h2>
        {bars.length > 0 && (
          <p className="font-semibold tabular-nums">
            {formatMoney(barsTotal(bars), currency, hidden)}
          </p>
        )}
      </div>
      {bars.length === 0 ? (
        <p className="text-muted text-sm">{empty}</p>
      ) : (
        <ol className="flex flex-col gap-2.5">
          {bars.map((bar) => (
            <li key={bar.key} className="flex flex-col gap-1">
              <div className="flex items-baseline justify-between gap-3 text-sm">
                <span className="min-w-0 truncate">
                  {bar.label}
                  <span className="text-muted">
                    {" "}
                    · {bar.count} lançamento{bar.count === 1 ? "" : "s"}
                  </span>
                </span>
                <span className="shrink-0 text-right tabular-nums">
                  {formatMoney(bar.total, currency, hidden)}
                  {!hidden && time?.(bar.total) && (
                    <span className="text-muted block text-xs">{time(bar.total)} de trabalho</span>
                  )}
                </span>
              </div>
              <div className="bg-mist h-2 overflow-hidden rounded-full" aria-hidden="true">
                <div
                  className="h-full rounded-full"
                  style={{
                    width: `${hidden ? 0 : bar.width}%`,
                    background: bar.key === "none" ? "var(--cat-other)" : "var(--series-1)",
                  }}
                />
              </div>
            </li>
          ))}
        </ol>
      )}
      {uncategorized !== null && (
        <p className="text-sm">
          {uncategorized}% dos gastos estão sem categoria. Em Lançamentos, filtre por &quot;Sem
          categoria&quot; para saber para onde foi.
        </p>
      )}
      {owed && (
        <p className="text-muted text-xs">
          Fora do total: {formatMoney(owed, currency, hidden)} que você pagou por outras pessoas
          (&quot;Para terceiros (a receber)&quot;). Não é gasto seu.
        </p>
      )}
      {bars.length > 0 && footer}
    </section>
  );
}

/** Entradas sem origem somam como renda: podem ser um reembolso ou a caixinha voltando. */
export function LooseIncomeNote({
  totals,
  hidden,
  onReconcile,
}: {
  totals: api.FinanceSummary["totals"];
  hidden: boolean;
  onReconcile: () => void;
}) {
  const loose = totals.filter((t) => t.kind === "income" && t.category_id === null);
  if (loose.length === 0) return null;
  const entries = loose.reduce((total, t) => total + t.count, 0);
  return (
    <section
      aria-label="Entradas sem origem"
      className="border-line bg-mist flex flex-wrap items-center justify-between gap-3 rounded-2xl border p-4 text-sm"
    >
      <p className="min-w-0 flex-1 basis-64">
        <strong className="font-semibold">
          {count(entries, "entrada sem origem soma", "entradas sem origem somam")}{" "}
          {loose.map((t) => formatMoney(t.total, t.currency, hidden)).join(" e ")} como renda.
        </strong>{" "}
        Foi reembolso ou dinheiro da caixinha? Diga qual é, para a renda ficar certa.
      </p>
      <button type="button" onClick={onReconcile} className={BTN_SECONDARY}>
        Conciliar
      </button>
    </section>
  );
}

function Transfers({ hidden, onChanged }: { hidden: boolean; onChanged: () => Promise<void> }) {
  const suggestions = useResource(api.listTransferSuggestions);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (suggestions.state.kind !== "ready" || suggestions.state.data.length === 0) return null;

  async function link(outgoing: string, incoming: string) {
    setBusy(true);
    setError(null);
    try {
      await api.linkTransfer(outgoing, incoming);
      await onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu certo.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section
      aria-labelledby="fin-transfers"
      className="border-line bg-mist flex flex-col gap-3 rounded-2xl border p-4"
    >
      <div>
        <h2 id="fin-transfers" className="font-display text-lg font-semibold">
          Parecem transferências entre suas contas
        </h2>
        <p className="text-muted text-sm">
          O mesmo valor saiu de uma conta e entrou em outra. Confirmando, não contam como gasto nem
          receita.
        </p>
      </div>
      <ul className="divide-line flex flex-col divide-y text-sm">
        {suggestions.state.data.map(({ outgoing, incoming }) => (
          <li key={outgoing.id} className="flex flex-wrap items-center justify-between gap-3 py-2">
            <span className="min-w-0">
              <span className="font-semibold tabular-nums">
                {formatMoney(incoming.amount, incoming.currency, hidden)}
              </span>{" "}
              em {formatDate(outgoing.posted_on)}: {outgoing.description} → {incoming.description}
            </span>
            <button
              type="button"
              disabled={busy}
              onClick={() => void link(outgoing.id, incoming.id)}
              className={BTN_SECONDARY}
            >
              É transferência
            </button>
          </li>
        ))}
      </ul>
      <p role="status" className="text-loss text-sm empty:hidden">
        {error ?? ""}
      </p>
    </section>
  );
}
