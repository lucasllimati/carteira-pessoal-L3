"use client";

import { useState } from "react";

import { MoneyInput, PercentInput } from "@/components/number-input";
import { FIELD, LABEL } from "@/components/ui";
import type { CoveredBill } from "@/lib/fixed-costs";
import { formatMoney } from "@/lib/format";
import { parseDecimalInput } from "@/lib/forms";
import { incomeGoal, monthsText } from "@/lib/income-goal";

/** "E se pagassem mais uma?": quanto falta investir e em quanto tempo. Só simula. */
export function WhatIfBill({
  rows,
  perMonth,
  yearlyPct,
}: {
  rows: CoveredBill[];
  perMonth: string;
  /** Rendimento da carteira hoje ("8.50"); `null` sem cotação nem custo. */
  yearlyPct: string | null;
}) {
  const open = rows.filter((row) => row.state !== "paid");
  const [billId, setBillId] = useState(open[0]?.id ?? "");
  const [pct, setPct] = useState(yearlyPct?.replace(".", ",") ?? "");
  const [saving, setSaving] = useState("500,00");
  if (open.length === 0) return null;
  const rate = parseDecimalInput(pct, 2);
  const each = parseDecimalInput(saving || "0", 2);
  const chosen = open.find((row) => row.id === billId) ?? open[0];
  const goal =
    rate && each
      ? incomeGoal({ bills: rows, billId: chosen.id, perMonth, yearlyPct: rate, saving: each })
      : null;
  return (
    <details className="text-sm">
      <summary className="cursor-pointer font-medium">E se pagassem mais uma?</summary>
      <div className="mt-3 flex flex-col gap-4">
        <div className="grid gap-3 sm:grid-cols-3">
          <label className={LABEL}>
            Conta
            <select
              value={chosen.id}
              onChange={(event) => setBillId(event.target.value)}
              className={FIELD}
            >
              {open.map((row) => (
                <option key={row.id} value={row.id}>
                  {row.name}
                </option>
              ))}
            </select>
          </label>
          <label className={LABEL}>
            Rendimento por ano (%)
            <PercentInput
              value={pct}
              onChange={(event) => setPct(event.target.value)}
              placeholder="8,00"
              className={FIELD}
            />
          </label>
          <label className={LABEL}>
            Guardar por mês (R$)
            <MoneyInput
              value={saving}
              onChange={(event) => setSaving(event.target.value)}
              placeholder="500,00"
              className={FIELD}
            />
          </label>
        </div>
        <p role="status" className="bg-mist rounded-xl p-4">
          {goal === null ? (
            "Informe um rendimento maior que zero e quanto você guarda."
          ) : (
            <>
              Para pagar também <strong>{chosen.name}</strong> e as contas mais baratas que ela,
              faltam {formatMoney(goal.missing, "BRL")} de proventos por mês. Isso pede cerca de{" "}
              <strong>{formatMoney(goal.capital.toFixed(2), "BRL")}</strong> a mais investidos
              {goal.months === null
                ? ". Guardando isso por mês, passaria de 100 anos."
                : `: uns ${monthsText(goal.months)}, guardando todo mês e reinvestindo os proventos.`}
            </>
          )}
        </p>
        <p className="text-muted text-xs">
          Simulação: repete o rendimento de hoje, sem inflação nem mudança de preço. Proventos podem
          cair. Não é recomendação de compra ou venda.
        </p>
      </div>
    </details>
  );
}
