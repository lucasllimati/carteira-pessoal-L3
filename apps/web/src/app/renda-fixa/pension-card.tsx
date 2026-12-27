"use client";

import { useState } from "react";

import { StatRow } from "@/components/charts/stat-row";
import { LoadError } from "@/components/load-error";
import { MoneyInput } from "@/components/number-input";
import { BTN_SECONDARY, CARD, CARD_TITLE, FIELD_BASE, LABEL, SUBTITLE } from "@/components/ui";
import { useScopedResource } from "@/components/use-scoped-resource";
import * as api from "@/lib/api";
import type { Holding, Pension, PensionPlanSummary } from "@/lib/api";
import { toCents } from "@/lib/decimal";
import { formatDate, formatMoney } from "@/lib/format";
import { DECIMAL_HINT, parseDecimalInput } from "@/lib/forms";

/** Previdência privada: o que foi pago no ano, quanto do PGBL ainda abate e as alíquotas. */
export function PensionCard({ holdings, hidden }: { holdings: Holding[]; hidden: boolean }) {
  const plans = holdings.filter((h) => h.pension_plan);
  if (plans.length === 0) return null;
  // Aporte, resgate ou edição de um plano muda a conta: relê.
  const scope = plans
    .map((h) => [h.id, h.pension_plan, h.pension_regime, h.entries, h.deposits].join(":"))
    .join("|");
  return <Loaded scope={scope} hidden={hidden} />;
}

function Loaded({ scope, hidden }: { scope: string; hidden: boolean }) {
  const { state, reload } = useScopedResource(api.getPension, scope);
  if (state.kind === "loading") {
    return (
      <div role="status" className="bg-surface h-48 animate-pulse rounded-2xl">
        <span className="sr-only">Carregando a previdência…</span>
      </div>
    );
  }
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  // Os planos são os da carteira principal, a da declaração.
  if (state.data.plans.length === 0) return null;
  return <Content key={scope} data={state.data} hidden={hidden} />;
}

function Content({ data, hidden }: { data: Pension; hidden: boolean }) {
  const hasPgbl = data.plans.some((plan) => plan.plan === "pgbl");
  return (
    <section aria-labelledby="previdencia" className={CARD}>
      <div>
        <h2 id="previdencia" className={CARD_TITLE}>
          Previdência privada
        </h2>
        <p className={SUBTITLE}>
          Os aportes que você registrou e as regras do imposto de renda. O app não calcula o imposto
          do resgate.
        </p>
      </div>
      {hasPgbl && <Room data={data} hidden={hidden} />}
      <ul className="divide-line divide-y">
        {data.plans.map((plan) => (
          <Plan key={plan.id} plan={plan} year={data.year} hidden={hidden} />
        ))}
      </ul>
      <p className="text-muted text-xs">
        Fontes:{" "}
        {data.sources.map((source, index) => (
          <span key={source.citation}>
            {index > 0 && " · "}
            <a href={source.url} target="_blank" rel="noreferrer" className="text-brand underline">
              {source.citation}
            </a>
          </span>
        ))}
        . {data.disclaimer}
      </p>
    </section>
  );
}

function Room({ data, hidden }: { data: Pension; hidden: boolean }) {
  const [income, setIncome] = useState("");
  const [room, setRoom] = useState<api.PensionRoom | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const money = (value: string) => formatMoney(value, "BRL", hidden);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    const amount = parseDecimalInput(income, 2);
    if (amount === null) {
      setError(`Informe o rendimento tributável do ano (${DECIMAL_HINT}).`);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      setRoom(await api.getPensionRoom(amount));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não foi possível calcular.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-3">
      <p className="text-sm">
        O PGBL abate até {data.deduction_pct}% do rendimento tributável do ano, na declaração
        completa e para quem também paga o INSS (ou já é aposentado). Em {data.year} você pagou{" "}
        <strong className="tabular-nums">{money(data.pgbl_year)}</strong>; vale o que for pago até{" "}
        {formatDate(data.last_day)}.
      </p>
      <form onSubmit={(event) => void submit(event)} noValidate className="flex flex-col gap-2">
        <div className="flex flex-wrap items-end gap-3">
          <label className={LABEL}>
            Rendimento tributável em {data.year}
            <MoneyInput
              value={income}
              onChange={(event) => {
                setIncome(event.target.value);
                setRoom(null);
              }}
              placeholder="100.000,00"
              aria-describedby="previdencia-dica"
              className={FIELD_BASE}
            />
          </label>
          <button type="submit" disabled={busy} className={BTN_SECONDARY}>
            {busy ? "Calculando…" : "Ver quanto ainda cabe"}
          </button>
        </div>
        <p id="previdencia-dica" className="text-muted text-xs">
          Salário, aluguéis e outros que pagam imposto na declaração, sem o 13º. O valor não é
          guardado.
        </p>
      </form>
      {error && (
        <p role="alert" className="text-loss text-sm font-medium">
          {error}
        </p>
      )}
      <div role="status">
        {room && (
          <StatRow
            stats={[
              { label: "Limite do ano", value: money(room.limit) },
              toCents(room.excess) > 0
                ? { label: "Passou do limite", value: money(room.excess), note: "não abate" }
                : { label: "Ainda cabe", value: money(room.room) },
            ]}
          />
        )}
      </div>
    </div>
  );
}

function Plan({ plan, year, hidden }: { plan: PensionPlanSummary; year: number; hidden: boolean }) {
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  return (
    <li className="flex flex-col gap-1.5 py-3 text-sm">
      <p className="flex flex-wrap items-baseline justify-between gap-x-3">
        <span className="min-w-0 font-semibold break-words">
          {plan.name} <span className="text-muted font-normal">· {plan.plan.toUpperCase()}</span>
        </span>
        <span className="font-semibold tabular-nums">{money(plan.current_value)}</span>
      </p>
      <p className="text-muted">
        Aportes: {money(plan.contributed)} no total, {money(plan.contributed_year)} em {year}.
      </p>
      {plan.regime === "progressive" && (
        <p className="text-muted">
          Tabela progressiva: o resgate tem 15% na fonte e o acerto é na declaração.
        </p>
      )}
      {plan.brackets && (
        <>
          <p>
            {plan.regime === null
              ? "Se escolher a tabela regressiva, no resgate de hoje: "
              : "No resgate de hoje: "}
            {plan.brackets.map((b) => `${b.pct}% sobre os ${money(b.amount)}`).join(" e ")}{" "}
            aportados
            {plan.plan === "vgbl"
              ? " (no VGBL, só o rendimento deles paga)."
              : " e o que eles renderam."}
          </p>
          {plan.next_drop && (
            <p className="text-muted">
              Em {formatDate(plan.next_drop.date)}, {money(plan.next_drop.amount)} caem para{" "}
              {plan.next_drop.pct}%.
            </p>
          )}
        </>
      )}
    </li>
  );
}
