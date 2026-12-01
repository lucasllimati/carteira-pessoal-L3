"use client";

import { useState } from "react";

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
import { DECIMAL_HINT, parseDecimalInput } from "@/lib/forms";
import { monthlyRate, simulate } from "@/lib/planning";

const HORIZON_MONTHS = 600; // 50 anos

function monthKey(start: Date, offset: number): string {
  const d = new Date(Date.UTC(start.getFullYear(), start.getMonth() + offset, 1));
  return `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, "0")}`;
}

function duration(months: number): string {
  const years = Math.floor(months / 12);
  const rest = months % 12;
  const parts = [
    years ? `${years} ${years === 1 ? "ano" : "anos"}` : "",
    rest ? `${rest} ${rest === 1 ? "mês" : "meses"}` : "",
  ].filter(Boolean);
  return parts.length ? parts.join(" e ") : "agora";
}

/**
 * Simulador (plano 2026-11-30, fase 4): a partir de quanto você tem (o patrimônio da
 * carteira, editável), quanto aporta por mês e uma rentabilidade ao ano, em quanto tempo
 * chega à meta, com o saldo projetado contra o total aportado. Estimativa simples:
 * rendimento constante, sem imposto nem inflação. Contas em centavos (`lib/planning.ts`).
 * Com os valores ocultos, o simulador fica fechado (o ponto de partida é o patrimônio).
 */
export function SimulatorCard({
  startingPoint,
  hidden,
}: {
  startingPoint: string;
  hidden: boolean;
}) {
  const [values, setValues] = useState({
    start: startingPoint.replace(".", ","),
    monthly: "1000",
    yearly: "10",
    target: "1000000",
  });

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

  const start = parseDecimalInput(values.start, 2);
  const monthly = parseDecimalInput(values.monthly, 2);
  const yearly = parseDecimalInput(values.yearly, 2);
  const target = parseDecimalInput(values.target, 2);
  const valid = start !== null && monthly !== null && yearly !== null && target !== null;
  const result = valid
    ? simulate({
        start,
        monthly,
        monthlyRatePct: monthlyRate(yearly),
        target,
        months: HORIZON_MONTHS,
      })
    : null;
  const now = new Date();
  const last = result?.points.at(-1);

  const field = (label: string, key: keyof typeof values, suffix?: string) => (
    <label className={LABEL}>
      {label}
      <span className="flex items-center gap-2">
        <input
          inputMode="decimal"
          value={values[key]}
          onChange={(e) => setValues({ ...values, [key]: e.target.value })}
          className={`${FIELD} w-full`}
        />
        {suffix && <span className="text-muted text-sm">{suffix}</span>}
      </span>
    </label>
  );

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
          constante, sem imposto nem inflação.
        </p>
      </div>
      <div className="grid gap-3 sm:grid-cols-4">
        {field("Hoje você tem (R$)", "start")}
        {field("Aporte por mês (R$)", "monthly")}
        {field("Rende ao ano", "yearly", "%")}
        {field("Meta (R$)", "target")}
      </div>
      {!valid || !result || !last ? (
        <p role="status" className="text-loss text-sm">
          Preencha os quatro campos com números ({DECIMAL_HINT}).
        </p>
      ) : (
        <>
          <p role="status" className="text-lg">
            {result.reachedAt === null ? (
              <>Em 50 anos você não chega à meta com esses números.</>
            ) : (
              <>
                Você chega à meta em{" "}
                <strong className="font-semibold">{duration(result.reachedAt)}</strong>
                {result.reachedAt > 0 && `, em ${formatMonthLong(monthKey(now, result.reachedAt))}`}
                .
              </>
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
