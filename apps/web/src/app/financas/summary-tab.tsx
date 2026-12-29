"use client";

import { useCallback, useState } from "react";

import { CardCreditsNote, FlowChart, MonthNumbers } from "@/components/finance-month";
import { LoadError } from "@/components/load-error";
import { Segmented } from "@/components/segmented";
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
  type CategoryTotal,
  type FinanceCategory,
} from "@/lib/finance";
import { sumMoney, toCents } from "@/lib/decimal";
import { entryOf } from "@/lib/entry-name";
import { formatDate, formatMoney, type CurrencyCode } from "@/lib/format";
import { activeMonths, averageIncome, closedMonths } from "@/lib/insights";
import type { SubSpending } from "@/lib/insights-month";
import { count } from "@/lib/plural";
import { workTime } from "@/lib/work-hours";

import { financeStory } from "@/lib/screen-stories";

import { BillPaymentsCard } from "./bill-payments";
import { DailyAllowanceCard } from "./daily-allowance";
import type { OpenEntries, TabName } from "./finance-view";
import { FirstSteps } from "./first-steps";
import { IncompleteMonths } from "./incomplete-months";
import { MonthBridge } from "./month-bridge";
import { MonthInsights } from "./month-insights";
import { MonthPath } from "./month-path";
import { NatureCard } from "./nature-card";
import { NormalCard } from "./normal-card";
import { Notices } from "./notices";
import { PaceCard } from "./pace-card";
import { SpendingExplorerCard } from "./spending-explorer";
import { countedAsSpending, MovedMoneyCard } from "./moved-money-card";
import { PaymentWaysCard } from "./payment-ways-card";
import { UnusualSpending } from "./unusual-spending";
import { useWorkHours, WorkHoursOption } from "./work-hours";
import { BTN_LINK, BTN_PRIMARY, BTN_SECONDARY, CARD, CARD_TITLE } from "@/components/ui";

export type MonthView = "path" | "bridge" | "spend" | "ways" | "normal" | "months";
/** Um gráfico por vez: a tela fica curta, e só o que está aberto é carregado. */
const VIEWS: { value: MonthView; label: string }[] = [
  { value: "path", label: "Caminho" },
  { value: "bridge", label: "Cascata" },
  { value: "spend", label: "Categorias" },
  { value: "ways", label: "Cartão, Pix e investido" },
  { value: "normal", label: "Contra o normal" },
  { value: "months", label: "6 meses" },
];

export function SummaryTab({
  month,
  categories,
  hidden,
  onChanged,
  onOpen,
  onEntries,
  view,
  onView,
  notices,
}: {
  month: string;
  categories: FinanceCategory[];
  hidden: boolean;
  onChanged: () => Promise<void>;
  onOpen: (tab: TabName) => void;
  onEntries: OpenEntries;
  /** O gráfico aberto; nulo, o que o mês permite. Fica com a tela, para não voltar ao trocar de mês. */
  view: MonthView | null;
  onView: (view: MonthView) => void;
  /** Os avisos que saem do histórico inteiro, e não do mês. */
  notices?: React.ReactNode;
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
        <p className="text-muted text-sm">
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
  const cameIn = categoryBars(data.totals, categories, "income", "BRL");
  const wentOut = categoryBars(data.totals, categories, "expense", "BRL");
  // Sem renda e gasto, o caminho pode não existir: aí as receitas aparecem em barras.
  const hasPath = [cameIn, wentOut].every((bars) => bars.some((b) => toCents(b.total) > 0));

  // Sem caminho a mostrar, abre em Categorias, que também traz as receitas.
  const shown = view ?? (hasPath ? "path" : "spend");
  const gaps = active.filter((a) => balanceGap(a.balance, a.bank_balance)).length;

  return (
    <div className="flex flex-col gap-4">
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

      <ToReconcileNote waiting={data.to_reconcile} onReconcile={() => onOpen("reconcile")} />

      <Notices>
        <BillPaymentsCard month={month} accounts={data.accounts} onChanged={onChanged} />
        {/* O cartão inteiro fica em Tendências; aqui, só quando ele muda os números do mês. */}
        {countedAsSpending(categories, data.totals).length > 0 && (
          <MovedMoneyCard
            month={month}
            categories={categories}
            accounts={data.accounts}
            totals={data.totals}
            hidden={hidden}
            onChanged={onChanged}
          />
        )}
        {data.transfer_suggestions > 0 && <Transfers hidden={hidden} onChanged={onChanged} />}
        {notices}
        <UnusualSpending month={month} categories={categories} hidden={hidden} />
        <InvoiceNote
          hasCard={active.some((a) => a.kind === "credit_card")}
          total={cardSpending(data.totals, categories)}
          hidden={hidden}
          onOpen={() => onOpen("accounts")}
        />
        <CardCreditsNote credits={data.card_credits} hidden={hidden} />
        <IncompleteMonths months={data.incomplete} />
        <OwedNote
          receivable={data.receivable}
          owed={data.owed}
          hidden={hidden}
          onOpen={() => onOpen("receivables")}
        />
      </Notices>

      <Segmented
        label="Gráfico do mês"
        value={shown}
        onChange={onView}
        options={VIEWS.filter(({ value }) => value !== "path" || hasPath)}
      />

      {shown === "path" && (
        <MonthPath month={month} categories={categories} hidden={hidden} onEntries={onEntries} />
      )}
      {shown === "bridge" && <MonthBridge income={cameIn} expense={wentOut} hidden={hidden} />}
      {shown === "spend" && (
        <>
          <SpendingExplorerCard
            month={month}
            categories={categories}
            hidden={hidden}
            onEntries={onEntries}
          />
          <MonthInsights month={month}>
            {(insights) => (
              <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-2 lg:[&>*:only-child]:col-span-2">
                {currencies.map((currency) => {
                  const spent = categoryBars(data.totals, categories, "expense", currency);
                  const timed = currency === "BRL" && income !== null;
                  return (
                    <div key={currency} className="flex flex-col gap-4">
                      <Bars
                        title={
                          currencies.length > 1 ? `Gastos do mês (${currency})` : "Gastos do mês"
                        }
                        bars={spent}
                        currency={currency}
                        hidden={hidden}
                        onEntries={onEntries}
                        way="out"
                        parts={currency === "BRL" ? insights?.parts : undefined}
                        empty="Nenhum gasto neste mês."
                        owed={owedSpending(data.totals, categories, currency)}
                        uncategorized={uncategorizedShare(spent)}
                        time={
                          timed && hours !== null
                            ? (value) => workTime(value, income, hours)
                            : undefined
                        }
                        footer={
                          timed && (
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
                      {/* O caminho do dinheiro já mostra de onde veio cada real. */}
                      {(currency !== "BRL" || !hasPath) && (
                        <Bars
                          title={
                            currencies.length > 1
                              ? `Receitas do mês (${currency})`
                              : "Receitas do mês"
                          }
                          bars={categoryBars(data.totals, categories, "income", currency)}
                          currency={currency}
                          hidden={hidden}
                          onEntries={onEntries}
                          way="in"
                          empty="Nenhuma receita neste mês."
                        />
                      )}
                    </div>
                  );
                })}
                {insights && (
                  <NatureCard
                    natures={insights.natures}
                    hidden={hidden}
                    onSetUp={() => onOpen("accounts")}
                  />
                )}
              </div>
            )}
          </MonthInsights>
        </>
      )}
      {shown === "ways" && (
        <PaymentWaysCard
          month={month}
          accounts={data.accounts}
          categories={categories}
          hidden={hidden}
          onEntries={onEntries}
        />
      )}
      {shown === "normal" && (
        <>
          <MonthInsights month={month}>
            {(insights) => insights && <PaceCard pace={insights.pace} hidden={hidden} />}
          </MonthInsights>
          <NormalCard month={month} categories={categories} hidden={hidden} onEntries={onEntries} />
        </>
      )}
      {shown === "months" &&
        (data.trend.length === 0 ? (
          <p className={`${CARD} text-muted text-sm`}>Ainda não há meses para mostrar.</p>
        ) : (
          currencies.map((currency) => (
            <FlowChart
              key={currency}
              trend={data.trend}
              closed={data.closed}
              month={data.month}
              currency={currency}
              hidden={hidden}
            />
          ))
        ))}

      {month === currentMonth() && currencies.includes("BRL") && (
        <DailyAllowanceCard
          summary={data}
          categories={categories}
          hidden={hidden}
          onEntries={() => onOpen("transactions")}
        />
      )}

      {/* Uma conta só, sem diferença do banco: o saldo já está nos números do topo. */}
      {(active.length > 1 || gaps > 0) && (
        <details className="bg-surface rounded-2xl px-5 sm:px-6">
          <summary className="focus-visible:outline-brand flex min-h-14 cursor-pointer flex-wrap items-center justify-between gap-x-3 focus-visible:outline-2">
            <h2 className={`${CARD_TITLE} mr-auto`}>Contas</h2>
            <span className="text-muted text-sm">
              {count(active.length, "conta")}
              {gaps > 0 && ` · ${gaps} com diferença do banco`}
            </span>
          </summary>
          <ul className="divide-line border-line divide-y border-t">
            {active.map((account) => {
              const gap = balanceGap(account.balance, account.bank_balance);
              return (
                <li key={account.id} className="py-3 text-sm">
                  <div className="flex items-baseline justify-between gap-3">
                    <span className="min-w-0">
                      <span className="font-medium">{account.name}</span>
                      <span className="text-muted">
                        {" "}
                        · {institutionLabel(account.institution)}
                        {account.last4 ? ` · final ${account.last4}` : ""}
                      </span>
                    </span>
                    <span className="shrink-0 font-semibold tabular-nums">
                      {formatMoney(account.balance, account.currency, hidden)}
                    </span>
                  </div>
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
          <button type="button" onClick={() => onOpen("balance")} className={`${BTN_LINK} py-3`}>
            Conferir com o banco
          </button>
        </details>
      )}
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
  way,
  parts,
  onEntries,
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
  way: "in" | "out";
  /** As subcategorias de cada categoria no mês. */
  parts?: ReadonlyMap<string, SubSpending[]>;
  onEntries: OpenEntries;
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
                <button
                  type="button"
                  onClick={() =>
                    onEntries({ category: bar.key, way: bar.key === "none" ? way : undefined })
                  }
                  className="focus-visible:outline-brand min-w-0 truncate rounded text-left hover:underline focus-visible:outline-2"
                >
                  {bar.label}
                  <span className="text-muted"> · {count(bar.count, "lançamento")}</span>
                </button>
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
              {parts?.has(bar.key) && (
                <details className="text-sm">
                  <summary className="text-muted cursor-pointer py-1 text-xs">
                    {count(parts.get(bar.key)?.length ?? 0, "subcategoria")}
                  </summary>
                  <ul className="border-line flex flex-col gap-1 border-l pl-3">
                    {parts.get(bar.key)?.map((part) => (
                      <li key={part.id} className="flex justify-between gap-3">
                        <span className="min-w-0 truncate">{part.name}</span>
                        <span className="shrink-0 tabular-nums">
                          {formatMoney(part.total, currency, hidden)}
                        </span>
                      </li>
                    ))}
                  </ul>
                </details>
              )}
            </li>
          ))}
        </ol>
      )}
      {uncategorized !== null && (
        <p className="text-sm">
          {uncategorized}% dos gastos estão sem categoria. Em Lançamentos, veja “Para resolver” e
          diga para onde foi cada um.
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

/** O que saiu em categorias de cartão ("Cartão de crédito"): a fatura inteira num gasto só. */
export function cardSpending(totals: CategoryTotal[], categories: FinanceCategory[]): string {
  const cards = new Set(
    categories.filter((c) => c.kind === "expense" && /^cart[aã]o/i.test(c.name)).map((c) => c.id),
  );
  return sumMoney(
    totals
      .filter((t) => t.currency === "BRL" && t.category_id !== null && cards.has(t.category_id))
      .map((t) => t.total),
  );
}

/** Sem o cartão cadastrado, a fatura não diz em que a pessoa gastou. */
export function InvoiceNote({
  hasCard,
  total,
  hidden,
  onOpen,
}: {
  hasCard: boolean;
  total: string;
  hidden: boolean;
  onOpen: () => void;
}) {
  if (hasCard || total === "0.00") return null;
  return (
    <section
      aria-label="Fatura do cartão"
      className="bg-surface flex flex-wrap items-center justify-between gap-3 rounded-2xl p-5 text-sm sm:px-6"
    >
      <p className="min-w-0 flex-1 basis-64">
        <strong className="font-semibold">
          A fatura do cartão entrou como um gasto só ({formatMoney(total, "BRL", hidden)}).
        </strong>{" "}
        Cadastre o cartão e importe a fatura para ver cada compra na categoria certa.
      </p>
      <button type="button" onClick={onOpen} className={BTN_SECONDARY}>
        Cadastrar o cartão
      </button>
    </section>
  );
}

/** Tudo o que devem à pessoa: a aba A receber mais o saldo de "Para terceiros". */
export function OwedNote({
  receivable,
  owed,
  hidden,
  onOpen,
}: {
  receivable: string;
  owed: string;
  hidden: boolean;
  onOpen: () => void;
}) {
  const total = sumMoney([receivable, owed]);
  if (total === "0.00") return null;
  return (
    <section
      aria-labelledby="fin-owed"
      className="bg-surface flex flex-wrap items-center justify-between gap-3 rounded-2xl p-5 sm:p-6"
    >
      <div className="min-w-0 flex-1 basis-56">
        <h2 id="fin-owed" className="text-muted text-sm">
          Te devem
        </h2>
        <p className="text-xl font-semibold tabular-nums">{formatMoney(total, "BRL", hidden)}</p>
        {owed !== "0.00" && (
          <p className="text-muted text-xs">
            Inclui {formatMoney(owed, "BRL", hidden)} da categoria &quot;Para terceiros (a
            receber)&quot;: o que você pagou por alguém menos o que já devolveram.
          </p>
        )}
      </div>
      <button type="button" onClick={onOpen} className={BTN_SECONDARY}>
        Ver quem deve
      </button>
    </section>
  );
}

/** Enquanto faltar resolver, devolução e caixinha podem contar como renda ou gasto. */
export function ToReconcileNote({
  waiting,
  onReconcile,
}: {
  waiting: number;
  onReconcile: () => void;
}) {
  if (waiting === 0) return null;
  return (
    <section
      aria-label="Falta resolver"
      className="border-line bg-mist flex flex-wrap items-center justify-between gap-3 rounded-2xl border p-4 text-sm"
    >
      <p className="min-w-0 flex-1 basis-64">
        <strong className="font-semibold">
          {waiting === 1 ? "Falta 1 lançamento" : `Faltam ${waiting} lançamentos`} para resolver.
        </strong>{" "}
        Até lá, os números abaixo podem contar devolução ou caixinha como renda e gasto.
      </p>
      <button type="button" onClick={onReconcile} className={BTN_PRIMARY}>
        Resolver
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
              em {formatDate(outgoing.posted_on)}: {entryOf(outgoing).name} →{" "}
              {entryOf(incoming).name}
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
