"use client";

import { useCallback, type ReactNode } from "react";

import { LoadError } from "@/components/load-error";
import { BTN_LINK, CARD, CARD_TITLE, KPI_1, KPI_LABEL, NOTICE, SUBTITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { dailyAllowance, type AllowanceInput, type DailyAllowance } from "@/lib/daily-allowance";
import { subtractMoney, sumMoney } from "@/lib/decimal";
import type { FinanceCategory } from "@/lib/finance";
import { formatMoney } from "@/lib/format";
import { todayIso } from "@/lib/forms";
import { count } from "@/lib/plural";
import { shortDate } from "@/lib/recurring";
import { whenFree } from "@/lib/when-free";

/** O que falta ler além do resumo. Previsão e faturas passam uma por vez na API. */
async function loadSources(
  summary: api.FinanceSummary,
): Promise<Pick<AllowanceInput, "due" | "projection" | "contribution" | "invoices">> {
  const { month } = summary;
  const cards = summary.accounts.filter(
    (a) => a.kind === "credit_card" && a.currency === "BRL" && !a.archived,
  );
  const [due, plans, projection] = await Promise.all([
    api.getRecurringDue(month),
    whenFree(() => api.getContributionPlan(month)),
    whenFree(() => api.getForecastProjection(month)),
  ]);
  const invoices: api.CardInvoice[] = [];
  for (const card of cards) {
    invoices.push(await whenFree(() => api.getCardInvoice(card.id, month)));
  }
  const contribution = plans.find((p) => p.currency === "BRL")?.months.at(-1) ?? null;
  return { due, projection, contribution, invoices };
}

/** "Quanto dá para gastar por dia" (ideia B1), no Resumo do mês em curso. */
export function DailyAllowanceCard({
  summary,
  categories,
  hidden,
  onEntries,
}: {
  summary: api.FinanceSummary;
  categories: FinanceCategory[];
  hidden: boolean;
  /** Abre os Lançamentos, onde ficam os recorrentes. */
  onEntries: () => void;
}) {
  const load = useCallback(() => loadSources(summary), [summary]);
  const { state, reload } = useResource(load);
  if (state.kind === "loading") {
    return (
      <div role="status" className="bg-surface h-44 animate-pulse rounded-2xl">
        <span className="sr-only">Calculando quanto dá para gastar por dia…</span>
      </div>
    );
  }
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  const allowance = dailyAllowance({ ...state.data, summary, categories, today: todayIso() });
  if (!allowance) return null;
  return <DailyAllowanceView allowance={allowance} hidden={hidden} onEntries={onEntries} />;
}

export function DailyAllowanceView({
  allowance,
  hidden,
  onEntries,
}: {
  allowance: DailyAllowance;
  hidden: boolean;
  onEntries: () => void;
}) {
  const { days, end, perDay, free, fixed, contribution, shortage, income } = allowance;
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  const positive = (value: string) => value !== "0.00" && !value.startsWith("-");
  const until = shortDate(end);
  const covered = [
    positive(fixed) && "as contas fixas pagas",
    positive(contribution) && "o aporte feito",
  ].filter(Boolean);
  const withoutContribution = sumMoney([free, contribution]);
  const missing = [
    // Com a receita do mês já recebida, o cadastro dela não muda nada na conta.
    income.source === "average" && positive(income.amount) && "o salário",
    !allowance.hasFixed && "as contas fixas (aluguel, luz, assinaturas)",
  ].filter(Boolean);

  return (
    <section aria-labelledby="fin-daily" className={CARD}>
      <div className="flex flex-col gap-1">
        <h2 id="fin-daily" className={CARD_TITLE}>
          Quanto dá para gastar por dia
        </h2>
        {perDay ? (
          <>
            <p className="flex flex-wrap items-baseline gap-x-2">
              <span className={KPI_1}>{money(perDay)}</span>
              <span className="text-muted text-sm">
                {days === 1 ? "hoje, o último dia do mês" : `por dia até ${until}`}
              </span>
            </p>
            <p className={SUBTITLE}>
              {days === 1 ? "" : `São ${count(days, "dia")}, contando hoje. `}Gastando isso, o mês
              fecha no zero{covered.length > 0 && `, com ${covered.join(" e ")}`}.
            </p>
          </>
        ) : (
          <>
            <p className="text-lg font-semibold">Neste mês não sobra para outros gastos.</p>
            <p className={SUBTITLE}>
              {free === "0.00"
                ? "O que entra já está todo comprometido."
                : `Faltam ${money(free.slice(1))} para o mês fechar no zero.`}
              {positive(contribution) &&
                positive(withoutContribution) &&
                ` Sem o aporte de ${money(contribution)}, sobrariam ${money(withoutContribution)}.`}
            </p>
          </>
        )}
      </div>

      {shortage && (
        <p className={NOTICE}>
          Atenção ao dinheiro em conta: há {money(shortage.cash)} e, até {until}, ainda vencem{" "}
          {[
            positive(shortage.invoices) && `${money(shortage.invoices)} em faturas`,
            positive(shortage.bills) && `${money(shortage.bills)} em contas fixas`,
          ]
            .filter(Boolean)
            .join(" e ")}
          {positive(income.amount) && ", mesmo contando com o que ainda deve entrar"}.
        </p>
      )}

      {missing.length > 0 && (
        <p className="text-sm">
          Para a conta ficar certa, cadastre {missing.join(" e ")} em Recorrentes, no topo dos
          Lançamentos.{" "}
          <button type="button" onClick={onEntries} className={BTN_LINK}>
            Abrir Lançamentos
          </button>
        </p>
      )}

      <details className="text-sm">
        <summary className="text-brand cursor-pointer font-medium">Ver a conta</summary>
        <dl className="divide-line mt-3 flex max-w-xl flex-col divide-y">
          <Row label={allowance.net.startsWith("-") ? "Faltou até hoje" : "Sobrou até hoje"}>
            {money(allowance.net)}
          </Row>
          <Row
            label="Ainda deve entrar"
            hint={
              income.source === "recurring"
                ? "Receitas dos Recorrentes que ainda não chegaram"
                : income.months > 0
                  ? `Média de ${count(income.months, "mês fechado", "meses fechados")} menos o que já entrou`
                  : undefined
            }
          >
            {money(income.amount)}
          </Row>
          <Row
            label="Contas que ainda faltam"
            hint="Recorrentes, previsões e parcelas que não chegaram"
          >
            {money(subtractMoney("0.00", fixed))}
          </Row>
          <Row
            label="Aporte do mês"
            hint={
              positive(contribution)
                ? "O combinado na carteira em uso ou o já feito, o que for maior"
                : undefined
            }
          >
            {money(subtractMoney("0.00", contribution))}
          </Row>
          <Row label={free.startsWith("-") ? "Falta no mês" : "Livre no mês"} strong>
            {money(free.startsWith("-") ? free.slice(1) : free)}
          </Row>
        </dl>
        <p className="text-muted mt-3 max-w-prose text-xs">
          A compra no cartão conta no dia da compra, então pagar a fatura não entra de novo. Só
          entram as contas em reais.
        </p>
      </details>
    </section>
  );
}

function Row({
  label,
  hint,
  strong = false,
  children,
}: {
  label: string;
  hint?: string;
  strong?: boolean;
  children: ReactNode;
}) {
  return (
    <div className="flex items-baseline justify-between gap-4 py-2">
      <dt className={strong ? "font-semibold" : KPI_LABEL}>
        {label}
        {hint && <span className="block text-xs">{hint}</span>}
      </dt>
      <dd className="font-semibold whitespace-nowrap tabular-nums">{children}</dd>
    </div>
  );
}
