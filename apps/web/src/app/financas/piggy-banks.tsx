"use client";

import { useState } from "react";

import { MoneyInput } from "@/components/number-input";
import { BTN_LINK, BTN_SECONDARY, CARD, CARD_TITLE, FIELD, LABEL, SUBTITLE } from "@/components/ui";
import * as api from "@/lib/api";
import { progressPercent } from "@/lib/decimal";
import { formatMoney, formatMonthLong } from "@/lib/format";
import { DECIMAL_HINT, parseDecimalInput } from "@/lib/forms";
import { count } from "@/lib/plural";

/**
 * Cofrinho dos gastos do ano (ideia B3): quanto guardar por mês para cada gasto previsto que não
 * é mensal (IPVA, seguro, matrícula). Sem nenhum gasto assim, o cartão não aparece.
 */
export function PiggyBanks({
  banks,
  hidden,
  onSaved,
}: {
  banks: api.PiggyBanks;
  hidden: boolean;
  onSaved: () => Promise<void>;
}) {
  const [editing, setEditing] = useState<string | null>(null);
  if (banks.items.length === 0) return null;
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  const done = banks.per_month === "0.00";
  return (
    <section aria-labelledby="cofrinho" className={CARD}>
      <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-3">
        <div className="min-w-0 flex-1 basis-64">
          <h2 id="cofrinho" className={CARD_TITLE}>
            Cofrinho dos gastos do ano
          </h2>
          <p className={SUBTITLE}>
            Guarde um pouco por mês e o gasto grande não pega você de surpresa.
          </p>
        </div>
        <p className="text-sm">
          <span className="text-muted block">Guardar neste mês</span>
          <span className="font-display text-2xl font-semibold tabular-nums">
            {!hidden && done ? "Nada: já está tudo guardado" : money(banks.per_month)}
          </span>
        </p>
      </div>
      <ul className="divide-line divide-y">
        {banks.items.map((item) => (
          <li key={item.forecast_id} className="flex flex-col gap-2 py-3 first:pt-0 last:pb-0">
            <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
              <span>
                <span className="font-medium">{item.name}</span>
                <span className="text-muted text-sm"> · {formatMonthLong(item.due)}</span>
              </span>
              <span className="font-semibold tabular-nums">
                {!hidden && item.missing === "0.00"
                  ? "✓ Guardado"
                  : `${money(item.per_month)} por mês`}
              </span>
            </div>
            {!hidden && (
              <div
                role="progressbar"
                aria-label={`Guardado para ${item.name}`}
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={Math.round(progressPercent(item.saved, item.amount))}
                className="bg-mist h-2 overflow-hidden rounded-full"
              >
                <div
                  className="bg-brand h-full rounded-full"
                  style={{ width: `${progressPercent(item.saved, item.amount)}%` }}
                />
              </div>
            )}
            <div className="text-muted flex flex-wrap items-center justify-between gap-2 text-sm">
              <span className="tabular-nums">
                {money(item.saved)} de {money(item.amount)} ·{" "}
                {count(item.months_left, "mês", "meses")} para guardar
              </span>
              {!hidden && (
                <button
                  type="button"
                  aria-expanded={editing === item.forecast_id}
                  onClick={() => setEditing(editing === item.forecast_id ? null : item.forecast_id)}
                  className={BTN_LINK}
                >
                  Já guardei<span className="sr-only"> para {item.name}</span>
                </button>
              )}
            </div>
            {editing === item.forecast_id && !hidden && (
              <SavedForm
                item={item}
                onSaved={async () => {
                  setEditing(null);
                  await onSaved();
                }}
              />
            )}
          </li>
        ))}
      </ul>
      <details className="text-muted text-sm">
        <summary className="cursor-pointer font-medium">Como é calculado</summary>
        <p className="mt-2 max-w-prose">
          O que falta guardar, dividido pelos meses até o gasto, contando este. Entram os gastos
          previstos que não são de todo mês. Quando o gasto acontece, o cofrinho da próxima vez
          começa do zero. O app não move dinheiro: só anota o que você diz que guardou.
        </p>
      </details>
    </section>
  );
}

function SavedForm({ item, onSaved }: { item: api.PiggyBank; onSaved: () => Promise<void> }) {
  const [saved, setSaved] = useState(item.saved === "0.00" ? "" : item.saved.replace(".", ","));
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function save(event: React.FormEvent) {
    event.preventDefault();
    const value = parseDecimalInput(saved, 2);
    if (value === null || value.startsWith("-")) {
      setMessage(`Informe o total guardado (${DECIMAL_HINT}).`);
      return;
    }
    setBusy(true);
    setMessage(null);
    try {
      await api.savePiggyBank(item.forecast_id, value, item.due);
      await onSaved();
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Não deu certo.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form
      onSubmit={(event) => void save(event)}
      noValidate
      className="bg-mist flex flex-wrap items-end gap-3 rounded-xl p-3"
    >
      <label className={LABEL}>
        Total já guardado (R$)
        <MoneyInput
          value={saved}
          onChange={(e) => setSaved(e.target.value)}
          className={`${FIELD} max-w-40`}
        />
      </label>
      <button type="submit" disabled={busy} className={BTN_SECONDARY}>
        Salvar
      </button>
      <p role="alert" className="text-loss basis-full text-sm empty:hidden">
        {message ?? ""}
      </p>
    </form>
  );
}
