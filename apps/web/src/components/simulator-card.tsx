"use client";

import { useDeferredValue, useMemo, useState } from "react";

import { MoneyInput, PercentInput } from "@/components/number-input";
import { ValueChart } from "@/components/charts/value-chart";
import { FIELD, LABEL } from "@/components/trade-form";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { subtractMoney } from "@/lib/decimal";
import {
  formatCompactMoney,
  formatMoney,
  formatMonth,
  formatMonthLong,
  toChartNumber,
} from "@/lib/format";
import { parseDecimalInput } from "@/lib/forms";
import { averageContribution } from "@/lib/contribution-plan";
import { pick } from "@/lib/plural";
import { whenFree } from "@/lib/when-free";
import { currentMonth, shiftMonth } from "@/lib/finance";
import {
  monthlyRate,
  reachedText,
  realYearlyRate,
  simulate,
  simulatorInputErrors,
  simulatorRates,
  targetForIncome,
} from "@/lib/planning";
import { CARD } from "./ui";

const HORIZON_MONTHS = 600; // 50 anos
/** Os 12 meses fechados: o mês em curso está pela metade e puxaria a média para baixo. */
const loadContributions = () =>
  whenFree(() => api.getContributionPlan(shiftMonth(currentMonth(), -1)));
/** CDI e IPCA públicos; sem eles (ou com erro), o simulador usa exemplos e diz isso. */
const loadPremises = () => api.getMarketPremises().catch(() => null);

type Fields = {
  start: string;
  monthly: string;
  yearly: string;
  inflation: string;
  target: string;
};

type Mode = "amount" | "income";

const MODE_LABEL: Record<Mode, string> = {
  amount: "Juntar um valor",
  income: "Viver de renda",
};

const LABELS: Record<keyof Fields, string> = {
  start: "Hoje você tem (R$)",
  monthly: "Aporte por mês (R$)",
  yearly: "Rende ao ano (%)",
  inflation: "Inflação ao ano (%)",
  target: "Meta (R$)",
};

/** Dos campos à conta: a meta (direta ou pela renda desejada) e a taxa já sem inflação. */
function plan(fields: Fields, mode: Mode) {
  const yearly = parseDecimalInput(fields.yearly, 2)!;
  const inflation = parseDecimalInput(fields.inflation, 2)!;
  const rate = monthlyRate(realYearlyRate(yearly, inflation));
  const typed = parseDecimalInput(fields.target, 2)!;
  const target = mode === "amount" ? typed : targetForIncome(typed, rate);
  return { rate, target };
}

function errorsOf(fields: Fields): Partial<Record<keyof Fields, string>> {
  const { start, monthly, yearly, target, inflation } = fields;
  const errors: Partial<Record<keyof Fields, string>> = simulatorInputErrors({
    start,
    monthly,
    yearly,
    target,
  });
  const parsed = parseDecimalInput(inflation, 2);
  if (parsed === null || parsed.startsWith("-") || Number(parsed) > 1000) {
    errors.inflation = "Use de 0% a 1.000% ao ano.";
  }
  return errors;
}

function monthKey(start: Date, offset: number): string {
  const d = new Date(Date.UTC(start.getFullYear(), start.getMonth() + offset, 1));
  return `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, "0")}`;
}

/**
 * Simulador (plano 2026-11-30, fase 4): a partir de quanto você tem (o patrimônio da
 * carteira, que acompanha a tela até você editar o campo), quanto aporta por mês e uma
 * rentabilidade ao ano, em quanto tempo chega à meta, com o saldo projetado contra o
 * total aportado. Estimativa simples: rendimento constante e sem imposto; a inflação informada sai da
 * rentabilidade (valores de hoje). Em "viver de renda", a meta é o patrimônio cujo
 * rendimento do mês paga a renda desejada.
 * Contas em centavos (`lib/planning.ts`); cada campo diz o próprio erro. Com os valores
 * ocultos, o simulador fica fechado (o ponto de partida é o patrimônio).
 */
export function SimulatorCard({
  startingPoint,
  hidden,
}: {
  startingPoint: string;
  hidden: boolean;
}) {
  const [edited, setEdited] = useState<Partial<Fields>>({});
  const [mode, setMode] = useState<Mode>("amount");
  const { state: contributions } = useResource(loadContributions);
  const { state: premisesState } = useResource(loadPremises);
  const rates = simulatorRates(premisesState.kind === "ready" ? premisesState.data : null);
  const average =
    contributions.kind === "ready"
      ? averageContribution(contributions.data.find((c) => c.currency === "BRL")?.months ?? [])
      : null;
  const fields: Fields = {
    start: edited.start ?? startingPoint.replace(".", ","),
    monthly: edited.monthly ?? (average ? average.perMonth.replace(".", ",") : "1000"),
    yearly: edited.yearly ?? rates.yearly,
    inflation: edited.inflation ?? rates.inflation,
    target: edited.target ?? (mode === "amount" ? "1000000" : "5000"),
  };
  // A conta (até 600 meses, com textos formatados) roda fora da digitação.
  // Chave em texto: o objeto muda a cada render, o texto só quando um campo muda.
  const deferredKey = useDeferredValue(JSON.stringify({ fields, mode }));
  const errors = errorsOf(fields);
  const valid = Object.keys(errors).length === 0;
  const result = useMemo(() => {
    const deferred = JSON.parse(deferredKey) as { fields: Fields; mode: Mode };
    if (Object.keys(errorsOf(deferred.fields)).length > 0) return null;
    const { rate, target } = plan(deferred.fields, deferred.mode);
    if (target === null) return { target: null, points: [], reachedAt: null };
    return {
      target,
      ...simulate({
        start: parseDecimalInput(deferred.fields.start, 2)!,
        monthly: parseDecimalInput(deferred.fields.monthly, 2)!,
        monthlyRatePct: rate,
        target,
        months: HORIZON_MONTHS,
      }),
    };
  }, [deferredKey]);

  if (hidden) {
    return (
      <section aria-labelledby="simulador" className="bg-surface rounded-2xl p-5 sm:p-6">
        <h2 id="simulador" className="font-display text-lg font-semibold">
          Simulador
        </h2>
        <p className="text-muted text-sm">
          Escondido junto com os valores. Toque no olho no topo (&quot;Mostrar valores&quot;) para
          simular.
        </p>
      </section>
    );
  }

  const now = new Date();
  const last = result?.points.at(-1);

  return (
    <section aria-labelledby="simulador" className={CARD}>
      <div>
        <h2 id="simulador" className="font-display text-lg font-semibold">
          Simulador
        </h2>
        <p className="text-muted max-w-prose text-sm">
          Em quanto tempo você chega lá aportando todo mês. Estimativa simples: rendimento constante
          e sem imposto. Informando a inflação, os valores são os de hoje. O ponto de partida é o
          patrimônio da carteira; edite à vontade.
        </p>
      </div>
      <fieldset className="flex flex-wrap gap-4 text-sm">
        <legend className="sr-only">Objetivo</legend>
        {(Object.keys(MODE_LABEL) as Mode[]).map((option) => (
          <label key={option} className="flex items-center gap-2">
            <input
              type="radio"
              name="simulador-objetivo"
              checked={mode === option}
              onChange={() => {
                setMode(option);
                setEdited({ ...edited, target: undefined });
              }}
              className="accent-brand size-4"
            />
            {MODE_LABEL[option]}
          </label>
        ))}
      </fieldset>
      <div className="grid gap-3 sm:grid-cols-5">
        {(Object.keys(LABELS) as (keyof Fields)[]).map((key) => {
          const Field = key === "yearly" || key === "inflation" ? PercentInput : MoneyInput;
          return (
            <label key={key} className={LABEL}>
              {key === "target" && mode === "income" ? "Renda por mês (R$)" : LABELS[key]}
              <Field
                value={fields[key]}
                aria-invalid={errors[key] ? true : undefined}
                aria-describedby={errors[key] ? `sim-${key}-erro` : undefined}
                onChange={(e) => setEdited({ ...edited, [key]: e.target.value })}
                className={`${FIELD} w-full`}
              />
              {errors[key] && (
                <span id={`sim-${key}-erro`} className="text-loss text-xs">
                  {errors[key]}
                </span>
              )}
            </label>
          );
        })}
      </div>
      {edited.monthly === undefined && contributions.kind !== "loading" && (
        <p className="text-muted text-sm">
          {average ? (
            <>
              O aporte por mês é a sua média{" "}
              {pick(
                average.months,
                "do último mês fechado",
                `dos últimos ${average.months} meses fechados`,
              )}
              : bolsa e renda fixa, menos vendas e resgates, sem a reserva. É o mesmo aporte do mês
              do Fechamento e das Metas. Mude para simular outro valor.
            </>
          ) : (
            <>
              Não deu para calcular a sua média (sem aportes em meses fechados, ou saiu mais do que
              entrou): R$ 1.000 por mês é só um exemplo.
            </>
          )}{" "}
        </p>
      )}
      {edited.yearly === undefined &&
        edited.inflation === undefined &&
        premisesState.kind !== "loading" && (
          <p className="text-muted text-sm">
            {rates.source === "market" ? (
              <>
                O rendimento parte do CDI recente ({rates.yearly}% ao ano) e a inflação, do IPCA dos
                12 meses até {rates.ipcaUntil ? formatMonthLong(rates.ipcaUntil) : "o último mês"} (
                {rates.inflation}%): o resultado sai em valores de hoje. Ações e FIIs podem render
                mais ou menos que isso, e o passado não garante o futuro.
              </>
            ) : rates.source === "cdi" ? (
              <>
                O rendimento parte do CDI recente ({rates.yearly}% ao ano). O IPCA do Banco Central
                não veio agora, então a inflação fica em 0% e os valores são nominais (o dinheiro
                vale menos lá na frente).
              </>
            ) : (
              <>
                Sem o CDI e o IPCA do Banco Central agora: 10% ao ano é só um exemplo e, sem
                inflação, os valores são nominais (o dinheiro vale menos lá na frente).
              </>
            )}
          </p>
        )}
      {valid && result && result.target === null && (
        <p role="status" className="text-loss text-sm">
          Com rentabilidade igual ou menor que a inflação não dá para viver de renda sem consumir o
          patrimônio.
        </p>
      )}
      {valid && result && result.target !== null && mode === "income" && (
        <p className="text-sm">
          Para essa renda sem gastar o principal:{" "}
          <strong className="tabular-nums">{formatMoney(result.target, "BRL")}</strong>.
        </p>
      )}
      {valid && result && last && (
        <>
          <p role="status" className="text-lg">
            {reachedText(result.reachedAt)}
            {result.reachedAt !== null && result.reachedAt > 0 && (
              <>, em {formatMonthLong(monthKey(now, result.reachedAt))}.</>
            )}
          </p>
          <dl className="grid gap-3 text-sm sm:grid-cols-3">
            <div>
              <dt className="text-muted">Saldo no fim</dt>
              <dd className="font-semibold tabular-nums">{formatMoney(last.balance, "BRL")}</dd>
            </div>
            <div>
              <dt className="text-muted">Total aportado</dt>
              <dd className="font-semibold tabular-nums">{formatMoney(last.contributed, "BRL")}</dd>
            </div>
            <div>
              <dt className="text-muted">Rendimento</dt>
              <dd className="font-semibold tabular-nums">
                {formatMoney(subtractMoney(last.balance, last.contributed), "BRL")}
              </dd>
            </div>
          </dl>
          {result.points.length > 1 && (
            <ValueChart
              ariaLabel="Saldo projetado e total aportado mês a mês"
              names={{ market: "Saldo projetado", invested: "Total aportado" }}
              step="meses"
              formatTick={(value) => formatCompactMoney(value, "BRL")}
              points={result.points.map((p) => {
                const month = monthKey(now, p.month);
                return {
                  key: `${month}-01`,
                  label: formatMonth(month),
                  title: formatMonthLong(month),
                  market: toChartNumber(p.balance),
                  invested: toChartNumber(p.contributed),
                  marketText: formatMoney(p.balance, "BRL"),
                  investedText: formatMoney(p.contributed, "BRL"),
                };
              })}
            />
          )}
        </>
      )}
    </section>
  );
}
