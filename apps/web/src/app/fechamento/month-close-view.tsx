"use client";

import { TermHint } from "@/components/term-hint";
import { useCallback, useState } from "react";

import { IncomeByTicker } from "@/components/income-by-ticker";
import { SignedMoney } from "@/components/finance";
import { CardCreditsNote } from "@/components/finance-month";
import { SpendingChanges } from "@/components/spending-changes";
import { GoalMilestones } from "@/components/goal-milestones";
import { EmptyState } from "@/components/card";
import { HowItWorks } from "@/components/how-it-works";
import { LoadError } from "@/components/load-error";
import { usePortfolio } from "@/components/portfolio-provider";
import { TableDownload } from "@/components/table-download";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { subtractMoney, sumMoney, toCents } from "@/lib/decimal";
import { categoryBars, currentMonth, shiftMonth } from "@/lib/finance";
import { formatMoney, formatMonthLong, formatShare } from "@/lib/format";
import { todayIso } from "@/lib/forms";
import { categoryChanges, monthClose, monthSentences, uncategorizedShare } from "@/lib/month-close";
import { monthAverages } from "@/lib/month-average";
import { CLOSE_COLUMNS, closeLines } from "@/lib/screen-tables";
import { subcategoryLine, topSubcategories } from "@/lib/subcategory-spending";
import { whenFree } from "@/lib/when-free";

import { MonthNav } from "../financas/finance-view";
import { ChallengeResults } from "../financas/month-challenges";
import { AverageCard } from "./average-card";
import { FlowCard } from "./flow-card";
import { LeftoverCard } from "./leftover-card";
import { CloseChecklist } from "./close-checklist-card";
import { MonthPerformance } from "./month-performance";
import { MonthTax } from "./month-tax";
import { BTN_SECONDARY, TILE } from "@/components/ui";

type FinanceStatus =
  | { kind: "loading" }
  | { kind: "error"; message: string; retry: () => Promise<void> }
  | { kind: "ready"; data: api.FinanceSummary };

const loadHistory = () => api.getHistory();
const NO_SUBS: ReturnType<typeof topSubcategories> = new Map();

/**
 * Fechamento do mês (plano 2026-11-30, fase 6): num lugar só, o que aconteceu no mês em
 * reais — aportes e vendas, proventos recebidos, quanto entrou e saiu em Finanças, o
 * que sobrou, a taxa de poupança, quanto da sobra virou aporte e os maiores gastos.
 * Abre no mês passado (o último fechado). "Imprimir ou salvar em PDF" usa a impressão do
 * navegador (menu, cabeçalho e barra do celular saem da folha). Respeita "ocultar".
 */
export function MonthCloseView() {
  const { hidden, activePortfolio } = usePortfolio();
  const [month, setMonth] = useState(() => shiftMonth(currentMonth(), -1));
  const history = useResource(loadHistory);
  const income = useResource(api.getIncome);
  const loadContribution = useCallback(
    () => whenFree(() => api.getContributionPlan(month)),
    [month],
  );
  const contribution = useResource(loadContribution);
  const contributed =
    contribution.state.kind === "ready"
      ? (contribution.state.data
          .find((c) => c.currency === "BRL")
          ?.months.find((m) => m.month === month) ?? null)
      : null;
  const loadFinance = useCallback(() => api.getFinanceSummary(month), [month]);
  const finance = useResource(loadFinance);
  const categories = useResource(api.listFinanceCategories);
  // Um extra: se falhar, os maiores gastos seguem sem a subcategoria.
  const loadSubs = useCallback(
    () =>
      Promise.all([api.getSubcategorySpending(month), api.listSubcategories()]).then(
        ([rows, names]) => ({ month, tops: topSubcategories(rows, names) }),
      ),
    [month],
  );
  const subs = useResource(loadSubs);
  const loadBefore = useCallback(() => api.getFinanceSummary(shiftMonth(month, -1)), [month]);
  const before = useResource(loadBefore);
  const beforeData =
    before.state.kind === "ready" && before.state.data.month === shiftMonth(month, -1)
      ? before.state.data
      : null;

  // Tudo de uma vez: chegando aos poucos, cada parte empurrava as de baixo. Só carteira e
  // proventos impedem o fechamento; as outras, se falharem, avisam no lugar delas.
  const loading = [history, income, contribution, finance, categories, before, subs].some(
    (r) => r.state.kind === "loading",
  );
  // Ao trocar de mês, a resposta anterior continua no estado até a nova chegar: só vale
  // a do mês escolhido (senão os gastos de outubro apareceriam sob novembro).
  const financeData =
    finance.state.kind === "ready" && finance.state.data.month === month
      ? finance.state.data
      : null;
  const financeStatus: FinanceStatus = financeData
    ? { kind: "ready", data: financeData }
    : finance.state.kind === "error"
      ? { kind: "error", message: finance.state.message, retry: finance.reload }
      : { kind: "loading" };
  const events = income.state.kind === "ready" ? income.state.data.events : [];
  const averages = monthAverages({
    month,
    trend: financeData?.trend ?? [],
    closed: financeData?.closed ?? [],
    incomeOf: (of) =>
      sumMoney(
        events
          .filter((e) => e.currency === "BRL" && e.pay_date.startsWith(`${of}-`))
          .map((e) => e.amount),
      ),
  });
  const failed = [history, income].find((r) => r.state.kind === "error");

  return (
    <div className="print-one-page flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="sr-only">Fechamento do mês</h1>
          <p className="text-muted text-sm print:hidden">
            O mês num lugar só: investimentos e proventos da carteira
            {activePortfolio ? ` "${activePortfolio.name}"` : ""} e o dinheiro do dia a dia
            (Finanças é da pessoa, igual em todas as carteiras).
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3 print:hidden">
          <MonthNav month={month} onChange={setMonth} />
          <button type="button" onClick={() => window.print()} className={BTN_SECONDARY}>
            Imprimir ou salvar em PDF
          </button>
        </div>
        <p className="hidden text-lg font-semibold print:block">
          Fechamento de {formatMonthLong(month)}
          {activePortfolio ? ` · ${activePortfolio.name}` : ""}
        </p>
      </div>

      {loading ? (
        <div key="carregando" role="status" className="bg-surface h-dvh animate-pulse rounded-2xl">
          <span className="sr-only">Montando o fechamento…</span>
        </div>
      ) : failed && failed.state.kind === "error" ? (
        <LoadError message={failed.state.message} onRetry={failed.reload} />
      ) : history.state.kind === "ready" && income.state.kind === "ready" ? (
        <Report
          month={month}
          close={monthClose({
            month,
            today: todayIso(),
            history: history.state.data,
            contribution: contributed,
            income: income.state.data.events,
            trend: financeData?.trend ?? [],
          })}
          finance={financeStatus}
          contributionError={
            contribution.state.kind === "error"
              ? { message: contribution.state.message, retry: contribution.reload }
              : null
          }
          categories={categories.state.kind === "ready" ? categories.state.data : null}
          hidden={hidden}
          before={beforeData}
          subs={
            subs.state.kind === "ready" && subs.state.data.month === month
              ? subs.state.data.tops
              : NO_SUBS
          }
          averages={averages}
          // A sobra é da pessoa; o aporte, da carteira em uso: só comparáveis na principal.
          isMain={activePortfolio?.is_main ?? false}
        />
      ) : null}

      <ChallengeResults month={month} hidden={hidden} />
      <MonthTax month={month} hidden={hidden} />
      <div className="print:hidden">
        <GoalMilestones currency="BRL" />
      </div>
    </div>
  );
}

function Report({
  month,
  close,
  contributionError,
  finance,
  categories,
  hidden,
  isMain,
  before,
  subs,
  averages,
}: {
  /** As maiores subcategorias de cada categoria. */
  subs: ReturnType<typeof topSubcategories>;
  before: api.FinanceSummary | null;
  averages: ReturnType<typeof monthAverages>;
  isMain: boolean;
  month: string;
  close: ReturnType<typeof monthClose>;
  contributionError: { message: string; retry: () => Promise<void> } | null;
  finance: FinanceStatus;
  /** `null` enquanto carrega ou se falhou: sem nomes, os maiores gastos não aparecem. */
  categories: Parameters<typeof categoryBars>[1] | null;
  hidden: boolean;
}) {
  const { partial } = close;
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  const sentences = monthSentences(close, money);
  // Conta nova: em vez de sete quadros com zero, uma frase e o próximo passo.
  const nothingInvested =
    !hidden &&
    close.invested === null &&
    close.bought === "0.00" &&
    close.sold === "0.00" &&
    close.contribution !== null &&
    close.contribution.done === "0.00";
  // Os maiores pelo valor (a lista de barras põe "Sem categoria" no fim, mesmo maior).
  const spending =
    finance.kind === "ready" && categories
      ? [...categoryBars(finance.data.totals, categories, "expense", "BRL")]
          .sort((a, b) => {
            const diff = subtractMoney(b.total, a.total);
            return /^-?0(\.0+)?$/.test(diff) ? 0 : diff.startsWith("-") ? -1 : 1;
          })
          .slice(0, 5)
      : [];
  const withoutCategory =
    finance.kind === "ready" && categories
      ? uncategorizedShare(categoryBars(finance.data.totals, categories, "expense", "BRL"))
      : null;
  const changes =
    finance.kind === "ready" && categories && before && !partial
      ? categoryChanges(
          categoryBars(finance.data.totals, categories, "expense", "BRL"),
          categoryBars(before.totals, categories, "expense", "BRL"),
        ).slice(0, 5)
      : [];
  const allSpending =
    finance.kind === "ready" && categories
      ? categoryBars(finance.data.totals, categories, "expense", "BRL")
      : [];
  return (
    <>
      <div className="flex sm:-mb-3 sm:justify-end print:hidden">
        <TableDownload
          hidden={hidden}
          screen={`fechamento-${month}`}
          what={`o fechamento de ${formatMonthLong(month)}`}
          columns={CLOSE_COLUMNS}
          rows={closeLines(close, allSpending)}
        />
      </div>
      {partial && (
        <p className="bg-mist rounded-2xl p-3 text-sm">
          Mês em andamento: os números vão só até hoje. A comparação com o mês anterior e a taxa de
          poupança aparecem quando ele fechar.
        </p>
      )}
      {!partial && (
        <CloseChecklist
          month={month}
          summary={finance.kind === "ready" ? finance.data : null}
          estimatedIncome={close.estimated !== "0.00"}
          uncategorized={withoutCategory !== null && withoutCategory !== "0.0"}
        />
      )}
      {sentences.length > 0 && (
        <section aria-labelledby="fech-resumo" className="bg-surface rounded-2xl p-5 sm:p-6">
          <h2 id="fech-resumo" className="font-display text-lg font-semibold">
            O mês em poucas palavras
          </h2>
          <ul className="mt-2 flex flex-col gap-1.5 text-sm">
            {sentences.map((sentence) => (
              <li key={sentence}>{sentence}</li>
            ))}
          </ul>
        </section>
      )}
      {finance.kind === "ready" && categories && close.earned !== null && close.spent !== null && (
        <FlowCard
          month={month}
          flow={{
            income: close.earned,
            expense: close.spent,
            categories: categoryBars(finance.data.totals, categories, "expense", "BRL"),
            invested: close.contribution?.done ?? null,
          }}
          categories={categories}
          withInvested={isMain}
          hidden={hidden}
        />
      )}
      {averages && !partial && <AverageCard averages={averages} money={money} />}
      <section aria-labelledby="fech-invest" className="flex flex-col gap-3">
        <h2 id="fech-invest" className="font-display text-lg font-semibold">
          Investimentos
        </h2>
        {nothingInvested ? (
          <EmptyState action={{ label: "Importar da B3", href: "/importar" }}>
            Nenhum investimento até {formatMonthLong(month)}.
          </EmptyState>
        ) : (
          <>
            <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4 print:grid-cols-4">
              <div className={TILE}>
                <dt className="text-muted text-sm">Compras na bolsa</dt>
                <dd className="text-xl font-semibold tabular-nums">{money(close.bought)}</dd>
              </div>
              <div className={TILE}>
                <dt className="text-muted text-sm">Vendas na bolsa</dt>
                <dd className="text-xl font-semibold tabular-nums">{money(close.sold)}</dd>
              </div>
              <div className={TILE}>
                <dt className="text-muted text-sm">Aporte do mês</dt>
                {close.contribution === null ? (
                  <dd className="text-xl">—</dd>
                ) : (
                  <>
                    <dd className="text-xl">
                      <SignedMoney
                        amount={close.contribution.done}
                        currency="BRL"
                        hidden={hidden}
                        gainLabel="entrou nos investimentos"
                        lossLabel="saiu dos investimentos"
                      />
                    </dd>
                    <dd className="text-muted text-xs">
                      Bolsa {money(close.contribution.stocks)}, renda fixa e outros{" "}
                      {money(close.contribution.holdings)}
                    </dd>
                  </>
                )}
              </div>
              <div className={TILE}>
                <dt className="text-muted text-sm">
                  {partial ? "Aplicado na bolsa até hoje" : "Aplicado na bolsa no fim do mês"}
                </dt>
                <dd className="text-xl font-semibold tabular-nums">
                  {close.invested === null ? "—" : money(close.invested)}
                </dd>
              </div>
            </dl>
            {contributionError && (
              <LoadError message={contributionError.message} onRetry={contributionError.retry} />
            )}
            <MonthPerformance month={month} hidden={hidden} partial={partial} />
            <HowItWorks>
              O aporte do mês é o que entrou menos o que saiu, em reais: compras e subscrições menos
              vendas na bolsa, e depósitos menos resgates na renda fixa, no Tesouro e nos fundos. A
              reserva fica fora. É o mesmo número das Metas. Compras, vendas e valor aplicado contam
              só a bolsa. O que está em dólar só entra na rentabilidade e no ganho da bolsa.
            </HowItWorks>
          </>
        )}
      </section>

      <section aria-labelledby="fech-proventos" className="flex flex-col gap-3">
        <h2 id="fech-proventos" className="font-display text-lg font-semibold">
          Proventos recebidos: {money(close.income)}
        </h2>
        {close.before && (
          <p className="text-muted text-sm">Mês anterior: {money(close.before.income)}</p>
        )}
        {close.estimated !== "0.00" && (
          <p className="text-muted text-sm">
            Desse total, {money(close.estimated)} ainda é estimativa do anúncio: confira no extrato.
          </p>
        )}
        {close.incomeByTicker.length === 0 ? (
          <p className="text-muted text-sm">Nenhum provento caiu em {formatMonthLong(month)}.</p>
        ) : (
          <IncomeByTicker items={close.incomeByTicker} money={money} />
        )}
      </section>

      <section aria-labelledby="fech-dia" className="flex flex-col gap-3">
        <h2 id="fech-dia" className="font-display text-lg font-semibold">
          Dinheiro do dia a dia
        </h2>
        {finance.kind === "loading" ? (
          <div role="status" className="bg-surface h-28 animate-pulse rounded-2xl">
            <span className="sr-only">Carregando Finanças do mês…</span>
          </div>
        ) : finance.kind === "error" ? (
          <LoadError message={finance.message} onRetry={finance.retry} />
        ) : close.earned === null || close.spent === null || close.leftover === null ? (
          <p className="text-muted text-sm">
            Sem movimento em Finanças neste mês. Importe o extrato ou lance os gastos para ver
            quanto sobrou.
          </p>
        ) : (
          <>
            <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4 print:grid-cols-4">
              <div className={TILE}>
                <dt className="text-muted text-sm">Entrou</dt>
                <dd className="text-xl font-semibold tabular-nums">{money(close.earned)}</dd>
                {close.before && (
                  <dd className="text-muted text-xs">Mês anterior: {money(close.before.earned)}</dd>
                )}
              </div>
              <div className={TILE}>
                <dt className="text-muted text-sm">Saiu</dt>
                <dd className="text-xl font-semibold tabular-nums">{money(close.spent)}</dd>
                {close.before && (
                  <dd className="text-muted text-xs">Mês anterior: {money(close.before.spent)}</dd>
                )}
              </div>
              <div className={TILE}>
                <dt className="text-muted text-sm">{partial ? "Sobrou até hoje" : "Sobrou"}</dt>
                <dd className="text-xl">
                  <SignedMoney
                    amount={close.leftover}
                    currency="BRL"
                    hidden={hidden}
                    gainLabel="sobrou"
                    lossLabel="faltou"
                  />
                </dd>
              </div>
              <div className={TILE}>
                <dt className="text-muted flex items-center gap-1.5 text-sm">
                  Taxa de poupança
                  <TermHint term="Taxa de poupança" />
                </dt>
                <dd className="text-xl font-semibold tabular-nums">
                  {close.savingsRate === null ? "—" : formatShare(close.savingsRate, hidden)}
                </dd>
                {partial && <dd className="text-muted text-xs">só com o mês fechado</dd>}
                {isMain && close.investedOfLeftover !== null && (
                  <dd className="text-muted text-xs">
                    {formatShare(close.investedOfLeftover, hidden)} da sobra virou aporte
                  </dd>
                )}
              </div>
            </dl>
            <CardCreditsNote
              credits={finance.data.card_credits.filter((c) => c.currency === "BRL")}
              hidden={hidden}
            />
            {month === shiftMonth(currentMonth(), -1) && toCents(close.leftover) > BigInt(0) && (
              <div className="print:hidden">
                <LeftoverCard leftover={close.leftover} finance={finance.data} hidden={hidden} />
              </div>
            )}
            {/* No papel, "Do salário ao investimento" já traz os maiores gastos. */}
            {spending.length > 0 && (
              <div className="flex flex-col gap-2 print:hidden">
                <h3 className="font-semibold">Maiores gastos</h3>
                {withoutCategory !== null && withoutCategory !== "0.0" && (
                  <p className="text-muted text-sm">
                    {formatShare(withoutCategory, hidden)} dos gastos do mês estão sem categoria.{" "}
                    <a
                      href="/financas?aba=lancamentos"
                      className="text-brand font-medium underline-offset-2 hover:underline print:hidden"
                    >
                      Categorizar
                    </a>
                  </p>
                )}
                <ol className="bg-surface divide-line divide-y rounded-2xl text-sm">
                  {spending.map((bar) => (
                    <li key={bar.key} className="flex justify-between gap-3 px-4 py-2.5">
                      <span>
                        {bar.label}
                        <span className="text-muted">
                          {" "}
                          · {bar.count} lançamento{bar.count === 1 ? "" : "s"}
                        </span>
                        {subs.has(bar.key) && (
                          <span className="text-muted block">
                            {subcategoryLine(subs.get(bar.key), money)}
                          </span>
                        )}
                      </span>
                      <span className="tabular-nums">{money(bar.total)}</span>
                    </li>
                  ))}
                </ol>
              </div>
            )}
            {changes.length > 0 && (
              <div className="flex flex-col gap-2">
                <h3 className="font-semibold">O que mudou desde o mês anterior</h3>
                <SpendingChanges changes={changes} hidden={hidden} />
              </div>
            )}
          </>
        )}
      </section>
    </>
  );
}
