"use client";

import { moveTab } from "@/lib/tabs";
import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import { LoadError } from "@/components/load-error";
import { Segmented } from "@/components/segmented";
import { usePortfolio } from "@/components/portfolio-provider";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { currentMonth, shiftMonth, tabFromQuery, TAB_SLUGS } from "@/lib/finance";
import { formatMonthLong } from "@/lib/format";
import type { Filters } from "@/lib/transaction-filters";
import { onEntriesAsked } from "@/lib/open-entries";
import { whenFree } from "@/lib/when-free";

import { AccountsTab } from "./accounts-tab";
import { BalanceTab } from "./balance-tab";
import { BankRefresh } from "./bank-refresh";
import { BanksTab } from "./banks-tab";
import { BudgetTab } from "./budget-tab";
import { CardsTab } from "./cards-tab";
import { ChargeAlerts, NO_SUGGESTIONS, YearFeesNote } from "./charge-alerts";
import { Glossary } from "./first-steps";
import { ForecastTab } from "./forecast-tab";
import { ImportTab } from "./import-tab";
import { IncomeTab } from "./income-tab";
import { LoansTab } from "./loans-tab";
import type { EntriesView } from "./entries-switch";
import { ReceivablesTab } from "./receivables-tab";
import { RemindersTab } from "./reminders-tab";
import { RulesTab } from "./rules-tab";
import { type MonthView, SummaryTab } from "./summary-tab";
import { TransactionsTab } from "./transactions-tab";
import { TrendsTab } from "./trends-tab";
import { WarrantiesTab } from "./warranties-tab";
import { ROW_ACTION } from "@/components/ui";

type Tab =
  | "summary"
  | "balance"
  | "trends"
  | "transactions"
  | "reconcile" // Lançamentos, já em "Para resolver"
  | "incomes" // Lançamentos, por renda
  | "reminders" // Lançamentos, os que têm lembrete
  | "receivables"
  | "budget"
  | "forecast"
  | "cards"
  | "loans"
  | "warranties"
  | "rules"
  | "accounts"
  | "import"
  | "banks";
/** Abre os lançamentos com estes filtros, no mês dado ou no escolhido. */
export type OpenEntries = (filters: Partial<Filters> & { month?: string }) => void;
const NO_FOCUS = { filters: {}, count: 0 };
type Group = "daily" | "setup";
/** O que se usa sempre e o que se arruma de vez em quando (T5). */
const TABS: Record<Group, { value: Tab; label: string }[]> = {
  daily: [
    { value: "summary", label: "Resumo" },
    { value: "balance", label: "Saldo" },
    { value: "transactions", label: "Lançamentos" },
    { value: "receivables", label: "A receber e a pagar" },
    { value: "budget", label: "Orçamento" },
    { value: "cards", label: "Cartões" },
    { value: "forecast", label: "Previsão" },
    { value: "loans", label: "Dívidas" },
    { value: "trends", label: "Tendências" },
    { value: "warranties", label: "Garantias" },
  ],
  setup: [
    { value: "accounts", label: "Contas e categorias" },
    { value: "import", label: "Importar extrato" },
    { value: "banks", label: "Bancos" },
    { value: "rules", label: "Regras" },
  ],
};
/** Abas que não dependem do mês escolhido. */
const NO_MONTH: Tab[] = ["loans", "warranties", "receivables", "reminders"];
/** Visões dentro de Lançamentos. */
const INSIDE_ENTRIES: Tab[] = ["reconcile", "incomes", "reminders"];
const ENTRIES_TAB = {
  all: "transactions",
  review: "reconcile",
  incomes: "incomes",
  reminders: "reminders",
} as const satisfies Record<EntriesView, Tab>;
const PANEL_ID = "painel-financas";
const tabId = (tab: Tab) => `aba-financas-${tab}`;

/**
 * Finanças (ADR 0014): contas, gastos e receitas do dia a dia, por pessoa (não pela
 * carteira de investimentos em uso). Contas e categorias são lidas uma vez e passadas
 * às abas; o mês vale para todas as abas, menos Regras, Contas e Importar.
 */
/** Rola só a faixa (não a página) até a aba aberta, no celular. */
function showInStrip(button: HTMLButtonElement | null) {
  const strip = button?.parentElement;
  if (button && strip) {
    strip.scrollLeft = button.offsetLeft - (strip.clientWidth - button.clientWidth) / 2;
  }
}

export function FinanceView() {
  const { hidden } = usePortfolio();
  const accounts = useResource(api.listFinanceAccounts);
  const categories = useResource(api.listFinanceCategories);
  // A aba vem do endereço (?aba=importar): link direto, atalho do "+" e recarregar.
  const wanted = useSearchParams().get("aba");
  const router = useRouter();
  const tab: Tab = tabFromQuery(wanted);
  const setTab = useCallback(
    (next: Tab) => {
      const slug = Object.entries(TAB_SLUGS).find(([, value]) => value === next)?.[0];
      router.replace(next === "summary" ? "/financas" : `/financas?aba=${slug}`, {
        scroll: false,
      });
    },
    [router],
  );
  /** A aba acesa: "Para resolver", "Lembretes" e "Por renda" ficam dentro de Lançamentos. */
  const strip: Tab = INSIDE_ENTRIES.includes(tab) ? "transactions" : tab;
  const group: Group = TABS.setup.some((t) => t.value === tab) ? "setup" : "daily";
  const tabs = TABS[group];
  const [month, setMonth] = useState(() => currentMonth());
  const [version, setVersion] = useState(0);
  const [view, setView] = useState<MonthView | null>(null);
  // Tocar num gráfico abre os lançamentos já filtrados; trocar de aba esquece o filtro.
  const [focus, setFocus] = useState<{ filters: Partial<Filters>; count: number }>(NO_FOCUS);
  const openTab = useCallback(
    (next: Tab) => {
      setFocus((old) => (old.count === 0 ? old : NO_FOCUS));
      setTab(next);
    },
    [setTab],
  );
  const openEntries: OpenEntries = ({ month: wantedMonth, ...filters }) => {
    if (wantedMonth) setMonth(wantedMonth);
    setFocus((old) => ({ filters, count: old.count + 1 }));
    setTab("transactions");
    window.scrollTo({ top: 0 });
  };
  // Um lançamento achado na busca do topo: abre o mês dele, já filtrado.
  useEffect(
    () =>
      onEntriesAsked(({ month: wantedMonth, search }) => {
        setMonth(wantedMonth);
        setFocus((old) => ({ filters: { q: search }, count: old.count + 1 }));
      }),
    [],
  );
  /** Em outro mês, o dia escolhido no calendário não existe mais. */
  const changeMonth = (next: string) => {
    setFocus(NO_FOCUS);
    setMonth(next);
  };
  // Sugestões pelo histórico: lidas uma vez, ao abrir Resumo, Previsão ou Regras (não a cada mês),
  // e de novo depois de aceitar uma. Falhou (servidor ocupado): as abas abrem sem elas.
  const [suggested, setSuggested] = useState<api.FinanceSuggestions | null>(null);
  const wantsSuggestions = tab === "summary" || tab === "forecast" || tab === "rules";
  // Uma leitura por vez (o servidor atende uma por pessoa): quem pede enquanto outra está
  // em andamento espera a mesma, em vez de levar um "ocupado" e esvaziar a lista.
  // Mudou algo durante a leitura: a resposta já nasce velha, então lê de novo antes de mostrar.
  const suggestionsVersion = useRef(0);
  const loadingSuggestions = useRef<Promise<void> | null>(null);
  const loadSuggestions = useCallback((): Promise<void> => {
    loadingSuggestions.current ??= (async () => {
      try {
        let read: number;
        let found: api.FinanceSuggestions;
        do {
          read = suggestionsVersion.current;
          found = await whenFree(api.getFinanceSuggestions);
        } while (read !== suggestionsVersion.current);
        setSuggested(found);
      } catch {
        setSuggested(NO_SUGGESTIONS);
      } finally {
        loadingSuggestions.current = null;
      }
    })();
    return loadingSuggestions.current;
  }, []);
  useEffect(() => {
    // Busca ao abrir a aba; o estado só muda depois da resposta da API.
    if (wantsSuggestions && suggested === null) void loadSuggestions();
  }, [wantsSuggestions, suggested, loadSuggestions]);
  // O que o histórico sugere mudou (um recorrente ou um lançamento novo): relê ao abrir a aba.
  const staleSuggestions = useCallback(() => {
    suggestionsVersion.current += 1;
    setSuggested(null);
  }, []);
  const changed = useCallback(async () => {
    setVersion((value) => value + 1);
    staleSuggestions();
    api.financeChanged(); // lançamento ou importação pode estourar (ou desfazer) um orçamento
    await Promise.all([accounts.reload(), categories.reload()]);
  }, [accounts, categories, staleSuggestions]);

  const ready = accounts.state.kind === "ready" && categories.state.kind === "ready";
  const failed =
    accounts.state.kind === "error"
      ? accounts.state
      : categories.state.kind === "error"
        ? categories.state
        : null;

  return (
    <div className="flex flex-col gap-6">
      <h1 className="sr-only">Finanças</h1>
      <div className="flex flex-col gap-4">
        {accounts.state.kind === "ready" && accounts.state.data.length === 0 && (
          <p className="text-muted text-sm">
            Importe o extrato do banco ou lance à mão as contas, os gastos e as receitas do dia a
            dia. As categorias aprendem com as suas correções, e as descrições ficam cifradas.
          </p>
        )}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Segmented
            label="Tipo de tela"
            value={group}
            onChange={(next) => openTab(TABS[next][0].value)}
            options={[
              { value: "daily", label: "Dia a dia" },
              { value: "setup", label: "Configurar" },
            ]}
          />
          {group === "daily" && !NO_MONTH.includes(tab) && (
            <MonthNav month={month} onChange={changeMonth} />
          )}
        </div>
        <div
          role="tablist"
          aria-label="Parte de Finanças"
          // No celular, uma faixa que rola de lado (em vez de três linhas de abas); a borda
          // direita esmaece para mostrar que há mais abas, e o espaço no fim deixa a última
          // aba sair do esmaecido.
          className="bg-mist relative flex w-fit max-w-full overflow-x-auto rounded-full [mask-image:linear-gradient(to_right,black_calc(100%-2.5rem),transparent)] p-1 text-sm font-medium lg:[mask-image:none]"
        >
          {tabs.map((option) => (
            <button
              key={option.value}
              type="button"
              role="tab"
              id={tabId(option.value)}
              aria-controls={PANEL_ID}
              aria-selected={strip === option.value}
              tabIndex={strip === option.value ? 0 : -1}
              data-tab={option.value}
              onKeyDown={(event) => {
                const next = moveTab(
                  tabs.map((t) => t.value),
                  strip,
                  event.key,
                );
                if (next === null) return;
                event.preventDefault();
                openTab(next);
                event.currentTarget.parentElement
                  ?.querySelector<HTMLButtonElement>(`[data-tab="${next}"]`)
                  ?.focus();
              }}
              ref={strip === option.value ? showInStrip : undefined}
              onClick={() => openTab(option.value)}
              className={`focus-visible:outline-brand min-h-11 shrink-0 rounded-full px-4 py-1.5 focus-visible:outline-2 focus-visible:-outline-offset-2 sm:min-h-0 ${
                strip === option.value ? "bg-accent text-on-accent" : "text-muted hover:text-ink"
              }`}
            >
              {option.label}
            </button>
          ))}
          <span aria-hidden="true" className="w-10 shrink-0 lg:hidden" />
        </div>
      </div>

      <div
        role="tabpanel"
        id={PANEL_ID}
        aria-labelledby={tabId(strip)}
        className="flex flex-col gap-6"
      >
        {failed && (
          <LoadError
            message={failed.message}
            onRetry={async () => {
              await Promise.all([accounts.reload(), categories.reload()]);
            }}
          />
        )}
        {!ready && !failed && (
          <div role="status" className="grid gap-4 sm:grid-cols-3">
            <span className="sr-only">Carregando Finanças…</span>
            {[0, 1, 2].map((i) => (
              <div key={i} className="bg-surface h-24 animate-pulse rounded-2xl" />
            ))}
          </div>
        )}
        {ready && accounts.state.kind === "ready" && categories.state.kind === "ready" && (
          <>
            {tab !== "banks" && <BankRefresh onChanged={changed} onOpen={() => openTab("banks")} />}
            {tab === "summary" && (
              <SummaryTab
                key={`${month}-${version}`}
                month={month}
                categories={categories.state.data}
                hidden={hidden}
                onChanged={changed}
                onOpen={openTab}
                onEntries={openEntries}
                view={view}
                onView={setView}
                notices={
                  suggested &&
                  month === currentMonth() && (
                    <>
                      <ChargeAlerts
                        rises={suggested.price_rises}
                        repeated={suggested.repeated}
                        hidden={hidden}
                      />
                      <YearFeesNote fees={suggested.fees} hidden={hidden} />
                    </>
                  )
                }
              />
            )}
            {tab === "balance" && (
              <BalanceTab
                key={month}
                month={month}
                hidden={hidden}
                onChanged={changed}
                onOpen={setTab}
              />
            )}
            {tab === "loans" && <LoansTab hidden={hidden} />}
            {tab === "warranties" && <WarrantiesTab />}
            {tab === "trends" && (
              <TrendsTab
                key={`${month}-${version}`}
                month={month}
                accounts={accounts.state.data}
                categories={categories.state.data}
                hidden={hidden}
                onChanged={changed}
                onOpen={openTab}
                onEntries={openEntries}
              />
            )}
            {tab === "incomes" && (
              <IncomeTab
                key={`${month}-${version}`}
                month={month}
                accounts={accounts.state.data}
                categories={categories.state.data}
                hidden={hidden}
                onView={(view) => setTab(ENTRIES_TAB[view])}
              />
            )}
            {tab === "reminders" && (
              <RemindersTab
                accounts={accounts.state.data}
                categories={categories.state.data}
                hidden={hidden}
                onView={(view) => setTab(ENTRIES_TAB[view])}
                onChanged={changed}
              />
            )}
            {(tab === "transactions" || tab === "reconcile") && (
              // Sem a versão na chave: salvar não fecha a janela nem os filtros.
              <TransactionsTab
                key={`${month}-${focus.count}`}
                start={focus.filters}
                review={tab === "reconcile"}
                onView={(view) => setTab(ENTRIES_TAB[view])}
                month={month}
                accounts={accounts.state.data}
                categories={categories.state.data}
                hidden={hidden}
                onChanged={changed}
                onRecurringChanged={staleSuggestions}
                onMonth={changeMonth}
                onOpen={setTab}
              />
            )}
            {tab === "receivables" && (
              <ReceivablesTab
                accounts={accounts.state.data}
                categories={categories.state.data}
                hidden={hidden}
                onChanged={changed}
              />
            )}
            {tab === "budget" && (
              <BudgetTab
                key={`${month}-${version}`}
                month={month}
                categories={categories.state.data}
                hidden={hidden}
              />
            )}
            {tab === "forecast" && (
              <ForecastTab
                key={`${month}-${version}`}
                month={month}
                categories={categories.state.data}
                accounts={accounts.state.data}
                hidden={hidden}
                suggested={suggested?.recurring ?? []}
                onSuggestionsChanged={loadSuggestions}
              />
            )}
            {tab === "cards" && (
              <CardsTab
                key={`${month}-${version}`}
                month={month}
                accounts={accounts.state.data}
                hidden={hidden}
                onChanged={changed}
                onOpen={setTab}
              />
            )}
            {tab === "rules" && (
              <RulesTab
                accounts={accounts.state.data}
                categories={categories.state.data}
                hidden={hidden}
                onChanged={changed}
                suggested={suggested?.rules ?? []}
                onSuggestionsChanged={loadSuggestions}
              />
            )}
            {tab === "accounts" && (
              <AccountsTab
                accounts={accounts.state.data}
                categories={categories.state.data}
                hidden={hidden}
                onChanged={changed}
              />
            )}
            {tab === "banks" && (
              <BanksTab accounts={accounts.state.data} hidden={hidden} onChanged={changed} />
            )}
            {tab === "import" && (
              <ImportTab
                accounts={accounts.state.data}
                categories={categories.state.data}
                hidden={hidden}
                onChanged={changed}
                onOpen={setTab}
                onSeeEntries={(imported) => {
                  setMonth(imported);
                  setTab("transactions");
                }}
              />
            )}
          </>
        )}
        <Glossary />
      </div>
    </div>
  );
}

export function MonthNav({
  month,
  onChange,
}: {
  month: string;
  onChange: (month: string) => void;
}) {
  const long = formatMonthLong(month);
  const label = long.charAt(0).toUpperCase() + long.slice(1);
  return (
    <div className="flex items-center gap-2" role="group" aria-label="Mês">
      <button
        type="button"
        onClick={() => onChange(shiftMonth(month, -1))}
        aria-label="Mês anterior"
        className={ROW_ACTION}
      >
        ←
      </button>
      <p aria-live="polite" className="min-w-40 text-center font-semibold">
        {label}
      </p>
      <button
        type="button"
        onClick={() => onChange(shiftMonth(month, 1))}
        aria-label="Próximo mês"
        className={ROW_ACTION}
      >
        →
      </button>
      {month !== currentMonth() && (
        <button
          type="button"
          onClick={() => onChange(currentMonth())}
          className="text-brand text-sm font-medium hover:underline"
        >
          Este mês
        </button>
      )}
    </div>
  );
}

export type TabName = Tab;
