"use client";

import { useState } from "react";

import { MoneyInput } from "@/components/number-input";
import * as api from "@/lib/api";
import type { ContributionMonth } from "@/lib/api";
import { contributionSummary, monthOutcome } from "@/lib/contribution-plan";
import { progressPercent } from "@/lib/decimal";
import { formatMoney, formatMonthLong, type CurrencyCode } from "@/lib/format";
import { DECIMAL_HINT, parseDecimalInput } from "@/lib/forms";
import { pick } from "@/lib/plural";
import { whenFree } from "@/lib/when-free";

import { LoadError } from "./load-error";
import { RevealGate } from "./reveal-gate";
import { FIELD, LABEL, toField } from "./trade-form";
import { CARD, BTN_SECONDARY } from "./ui";
import { useResource } from "./use-resource";

const loadPlan = () => whenFree(() => api.getContributionPlan());

/** Quanto a pessoa combinou aportar por mês e quanto entrou de dinheiro novo. */
export function ContributionPlanCard({
  currency,
  hidden,
}: {
  currency: CurrencyCode;
  hidden: boolean;
}) {
  const { state, reload } = useResource(loadPlan);
  // Sem movimento nem plano em dólar a API não manda a moeda: dá para combinar mesmo assim.
  const months =
    state.kind === "ready" ? (state.data.find((c) => c.currency === currency)?.months ?? []) : [];
  const planned = months.at(-1)?.planned ?? null;

  return (
    <section aria-labelledby="aporte-planejado" className={CARD}>
      <div>
        <h2 id="aporte-planejado" className="font-display text-lg font-semibold">
          Aporte do mês: planejado e feito
        </h2>
        <p className="text-muted max-w-prose text-sm">
          O feito é o dinheiro novo: compras e aplicações menos vendas e resgates. Trocar um
          investimento por outro se anula. A reserva de emergência fica fora.
        </p>
      </div>
      {state.kind === "loading" && (
        <p role="status" className="text-muted text-sm">
          Somando os aportes…
        </p>
      )}
      {state.kind === "error" && <LoadError message={state.message} onRetry={reload} />}
      {state.kind === "ready" && (
        <>
          {months.length > 0 && (
            <ContributionProgress months={months} currency={currency} hidden={hidden} />
          )}
          {/* Ocultar de novo fecha o formulário que já tinha sido aberto. */}
          <RevealGate key={String(hidden)} hidden={hidden}>
            <PlanForm
              key={`${currency}-${planned ?? ""}`}
              currency={currency}
              planned={planned}
              onSaved={reload}
            />
          </RevealGate>
        </>
      )}
    </section>
  );
}

export function ContributionProgress({
  months,
  currency,
  hidden,
}: {
  months: ContributionMonth[];
  currency: CurrencyCode;
  hidden: boolean;
}) {
  const summary = contributionSummary(months);
  if (!summary) return null;
  const { current, past } = summary;
  const money = (value: string) => formatMoney(value, currency, hidden);
  // Oculto: nem o dinheiro nem se cumpriu ou não (quem olha a tela saberia).
  const outcome = hidden ? null : monthOutcome(current);
  return (
    <div className="flex flex-col gap-3">
      <p className="text-sm">
        <span className="font-display text-2xl font-semibold tabular-nums">
          {money(current.done)}
        </span>{" "}
        em {formatMonthLong(current.month)}
        {current.planned !== null && (
          <>
            , de <span className="font-semibold tabular-nums">{money(current.planned)}</span>{" "}
            planejados
          </>
        )}
      </p>
      {current.planned !== null && (
        <span aria-hidden="true" className="bg-mist block h-2.5 overflow-hidden rounded-full">
          <span
            className="bg-chart block h-full rounded-full"
            style={{ width: `${hidden ? 0 : progressPercent(current.done, current.planned)}%` }}
          />
        </span>
      )}
      <p className="text-muted text-sm tabular-nums">
        Bolsa {money(current.stocks)}, renda fixa e outros {money(current.holdings)}.
      </p>
      {outcome?.kind === "short" && (
        <p className="text-sm">
          Faltam <span className="font-semibold tabular-nums">{money(outcome.amount)}</span> para o
          combinado deste mês.
        </p>
      )}
      {outcome?.kind === "kept" && (
        <p className="text-gain text-sm font-semibold">✓ Você já cumpriu o combinado deste mês.</p>
      )}
      {past.length > 0 && (
        <details className="text-sm">
          <summary className="cursor-pointer py-2 font-semibold">
            {summary.planned > 0 && !hidden
              ? `Cumpriu ${summary.kept} de ${summary.planned} ${pick(summary.planned, "mês", "meses")} com plano`
              : "Meses anteriores"}
          </summary>
          <ul className="divide-line divide-y">
            {past.map((month) => (
              <PastMonth key={month.month} month={month} money={money} hidden={hidden} />
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}

function PastMonth({
  month,
  money,
  hidden,
}: {
  month: ContributionMonth;
  money: (value: string) => string;
  hidden: boolean;
}) {
  const outcome = hidden ? null : monthOutcome(month);
  return (
    <li className="flex flex-wrap justify-between gap-x-4 gap-y-1 py-2 tabular-nums">
      <span>{formatMonthLong(month.month)}</span>
      <span>
        <span className="font-semibold">{money(month.done)}</span>
        {month.planned !== null && (
          <span className="text-muted"> de {money(month.planned)}</span>
        )}{" "}
        {outcome?.kind === "kept" && <span className="text-gain font-semibold">✓ cumpriu</span>}
        {outcome?.kind === "short" && (
          <span className="text-warn-ink">faltaram {money(outcome.amount)}</span>
        )}
        {outcome?.kind === "no_plan" && <span className="text-muted">sem plano</span>}
      </span>
    </li>
  );
}

function PlanForm({
  currency,
  planned,
  onSaved,
}: {
  currency: CurrencyCode;
  planned: string | null;
  onSaved: () => Promise<void>;
}) {
  const [text, setText] = useState(planned === null ? "" : toField(planned.replace(/\.00$/, "")));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const empty = text.trim() === "";
  const value = empty ? null : parseDecimalInput(text, 2);
  // Zero não é plano: para tirar, deixa vazio.
  const invalid = !empty && (value === null || !/[1-9]/.test(value) || value.startsWith("-"));

  async function save(event: React.FormEvent) {
    event.preventDefault();
    if (invalid) return;
    setBusy(true);
    setError(null);
    try {
      await api.putContributionPlan(currency, value);
      await onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não foi possível salvar.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={save} className="flex flex-col gap-2">
      <div className="flex flex-wrap items-end gap-3">
        <label className={LABEL}>
          Quero aportar por mês ({currency === "BRL" ? "R$" : "US$"})
          <MoneyInput
            value={text}
            placeholder="sem plano"
            aria-invalid={invalid || undefined}
            onChange={(event) => setText(event.target.value)}
            className={`${FIELD} w-48`}
          />
        </label>
        <button
          type="submit"
          disabled={busy || invalid || (empty && planned === null)}
          className={BTN_SECONDARY}
        >
          {busy ? "Salvando…" : "Salvar plano"}
        </button>
      </div>
      {invalid && (
        <p className="text-loss text-xs">Digite um valor maior que zero: {DECIMAL_HINT}.</p>
      )}
      {error && (
        <p role="alert" className="text-loss text-sm">
          {error}
        </p>
      )}
      <p className="text-muted text-xs">
        Vale deste mês em diante; os meses passados ficam com o que estava combinado. Deixe vazio
        para não ter plano.
      </p>
    </form>
  );
}
