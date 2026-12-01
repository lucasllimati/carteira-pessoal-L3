"use client";

import { useDeferredValue, useMemo, useState } from "react";

import { ValueChart } from "@/components/charts/value-chart";
import { FIELD, LABEL } from "@/components/trade-form";
import { subtractMoney } from "@/lib/decimal";
import {
  formatCompactMoney,
  formatMoney,
  formatMonth,
  formatMonthLong,
  toChartNumber,
} from "@/lib/format";
import { parseDecimalInput } from "@/lib/forms";
import { monthlyRate, reachedText, simulate, simulatorInputErrors } from "@/lib/planning";

const HORIZON_MONTHS = 600; // 50 anos

type Fields = { start: string; monthly: string; yearly: string; target: string };

const LABELS: Record<keyof Fields, string> = {
  start: "Hoje você tem (R$)",
  monthly: "Aporte por mês (R$)",
  yearly: "Rende ao ano (%)",
  target: "Meta (R$)",
};

function monthKey(start: Date, offset: number): string {
  const d = new Date(Date.UTC(start.getFullYear(), start.getMonth() + offset, 1));
  return `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, "0")}`;
}

/**
 * Simulador (plano 2026-11-30, fase 4): a partir de quanto você tem (o patrimônio da
 * carteira, que acompanha a tela até você editar o campo), quanto aporta por mês e uma
 * rentabilidade ao ano, em quanto tempo chega à meta, com o saldo projetado contra o
 * total aportado. Estimativa simples: rendimento constante, sem imposto nem inflação.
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
  const fields: Fields = {
    start: edited.start ?? startingPoint.replace(".", ","),
    monthly: edited.monthly ?? "1000",
    yearly: edited.yearly ?? "10",
    target: edited.target ?? "1000000",
  };
  // A conta (até 600 meses, com textos formatados) roda fora da digitação.
  // Chave em texto: o objeto muda a cada render, o texto só quando um campo muda.
  const deferredKey = useDeferredValue(JSON.stringify(fields));
  const errors = simulatorInputErrors(fields);
  const valid = Object.keys(errors).length === 0;
  const result = useMemo(() => {
    const deferred = JSON.parse(deferredKey) as Fields;
    if (Object.keys(simulatorInputErrors(deferred)).length > 0) return null;
    return simulate({
      start: parseDecimalInput(deferred.start, 2)!,
      monthly: parseDecimalInput(deferred.monthly, 2)!,
      monthlyRatePct: monthlyRate(parseDecimalInput(deferred.yearly, 2)!),
      target: parseDecimalInput(deferred.target, 2)!,
      months: HORIZON_MONTHS,
    });
  }, [deferredKey]);

  if (hidden) {
    return (
      <section aria-labelledby="simulador" className="bg-surface rounded-2xl p-5 sm:p-6">
        <h2 id="simulador" className="font-display text-lg font-semibold">
          Simulador
        </h2>
        <p className="text-muted text-sm">
          Escondido junto com os valores. Use &quot;Mostrar valores&quot;, no topo, para simular.
        </p>
      </section>
    );
  }

  const now = new Date();
  const last = result?.points.at(-1);

  return (
    <section
      aria-labelledby="simulador"
      className="bg-surface flex flex-col gap-5 rounded-2xl p-5 sm:p-6"
    >
      <div>
        <h2 id="simulador" className="font-display text-lg font-semibold">
          Simulador
        </h2>
        <p className="text-muted max-w-prose text-sm">
          Em quanto tempo você chega lá aportando todo mês. Estimativa simples: rendimento
          constante, sem imposto nem inflação. O ponto de partida é o patrimônio da carteira; edite
          à vontade.
        </p>
      </div>
      <div className="grid gap-3 sm:grid-cols-4">
        {(Object.keys(LABELS) as (keyof Fields)[]).map((key) => (
          <label key={key} className={LABEL}>
            {LABELS[key]}
            <input
              inputMode="decimal"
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
        ))}
      </div>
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
