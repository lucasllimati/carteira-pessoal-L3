"use client";

import Link from "next/link";

import { LoadError } from "@/components/load-error";
import { CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { formatMoney } from "@/lib/format";
import { todayIso } from "@/lib/forms";
import { closedMonths } from "@/lib/insights";
import { EXPENSIVE_PCT, leftoverPlan, RESERVE_MONTHS, type LeftoverStep } from "@/lib/leftover";

/**
 * Para onde vai o que sobrou (ideia B10), só no último mês fechado: a reserva, as dívidas e
 * os objetivos são os de hoje, e com um mês antigo a conta não faria sentido.
 */
export function LeftoverCard({
  leftover,
  finance,
  hidden,
  redeemed = false,
}: {
  /** O dinheiro é de um investimento que venceu, não da sobra do mês. */
  redeemed?: boolean;
  leftover: string;
  finance: api.FinanceSummary;
  hidden: boolean;
}) {
  const reserve = useResource(api.getReserve);
  const loans = useResource(api.listLoans);
  const objectives = useResource(api.listObjectives);
  const failed = [reserve, loans, objectives].find((r) => r.state.kind === "error");
  if (failed?.state.kind === "error") {
    return (
      <LoadError
        message={failed.state.message}
        onRetry={async () => {
          await Promise.all([reserve.reload(), loans.reload(), objectives.reload()]);
        }}
      />
    );
  }
  if (
    reserve.state.kind !== "ready" ||
    loans.state.kind !== "ready" ||
    objectives.state.kind !== "ready"
  ) {
    return (
      <div role="status" className="bg-surface h-40 animate-pulse rounded-2xl">
        <span className="sr-only">Montando a sugestão…</span>
      </div>
    );
  }
  const steps = leftoverPlan({
    leftover,
    reserve: reserve.state.data.find((r) => r.currency === "BRL") ?? null,
    closed: closedMonths(finance.closed, "BRL", finance.month),
    loans: loans.state.data,
    objectives: objectives.state.data,
    accounts: finance.accounts,
    today: todayIso(),
  });
  return <LeftoverSteps leftover={leftover} steps={steps} hidden={hidden} redeemed={redeemed} />;
}

export function LeftoverSteps({
  leftover,
  steps,
  hidden,
  redeemed = false,
}: {
  redeemed?: boolean;
  leftover: string;
  steps: LeftoverStep[];
  hidden: boolean;
}) {
  if (steps.length === 0) return null;
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  return (
    <section aria-labelledby="fech-sobra" className={redeemed ? "flex flex-col gap-3" : CARD}>
      <div>
        <h3 id="fech-sobra" className={CARD_TITLE}>
          {redeemed ? "Para onde vai o que venceu" : "Para onde vai o que sobrou"}
        </h3>
        <p className={SUBTITLE}>
          Uma ordem para os {money(leftover)} que {redeemed ? "voltaram" : "sobraram no mês"}.
        </p>
      </div>
      <ol className="divide-line divide-y text-sm">
        {steps.map((step, index) => (
          <li key={step.key} className="flex items-baseline justify-between gap-4 py-2.5">
            <span>
              <span className="text-muted tabular-nums">{index + 1}. </span>
              <Link href={step.href} className="text-brand font-medium hover:underline">
                {step.label}
              </Link>
              {!hidden && <span className="text-muted block">{step.why}</span>}
            </span>
            <span className="font-semibold whitespace-nowrap tabular-nums">
              {money(step.amount)}
            </span>
          </li>
        ))}
      </ol>
      <details className="text-sm">
        <summary className="cursor-pointer font-medium">Como é calculado</summary>
        <p className="text-muted mt-2">
          Primeiro a reserva, até a sua meta (sem meta, {RESERVE_MONTHS} meses de gastos). Depois as
          dívidas com juros a partir de {EXPENSIVE_PCT}% ao ano, da mais cara para a mais barata, e
          os objetivos com prazo. O resto fica para investir. Se você já deu destino a esse
          dinheiro, desconte antes.
        </p>
      </details>
      <p className="text-muted text-xs">
        É uma ordem sugerida, não uma recomendação de investimento.
      </p>
    </section>
  );
}
