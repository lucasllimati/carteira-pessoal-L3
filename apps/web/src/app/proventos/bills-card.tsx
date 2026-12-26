"use client";

import Link from "next/link";

import { BTN_LINK, CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { divideMoney, sumMoney } from "@/lib/decimal";
import { currentMonth } from "@/lib/finance";
import { type Bill, coveredBills, monthlyBills } from "@/lib/fixed-costs";
import { formatMoney } from "@/lib/format";
import { count } from "@/lib/plural";

import { WhatIfBill } from "./what-if-bill";

/** As contas fixas da pessoa; sem nenhuma cadastrada, o gasto médio de cada categoria. */
async function loadBills(): Promise<{ bills: Bill[]; fixed: boolean }> {
  const month = currentMonth();
  const [recurring, summary] = await Promise.all([
    api.listRecurring(),
    api.getFinanceSummary(month),
  ]);
  const bills = monthlyBills(recurring, summary.accounts, month);
  if (bills.length > 0) return { bills, fixed: true };
  const [history, categories] = await Promise.all([
    api.getSpendingHistory(month),
    api.listFinanceCategories(),
  ]);
  const names = new Map(categories.map((c) => [c.id, c.name]));
  return {
    fixed: false,
    bills: history.rows.flatMap((row) => {
      const name = row.category_id && names.get(row.category_id);
      return name ? [{ id: row.category_id ?? name, name, amount: row.average }] : [];
    }),
  };
}

/** Quais contas os proventos já pagam, uma a uma. Some para quem não usa Finanças. */
export function BillsCard({
  lastTwelve,
  yearlyPct,
  hidden,
}: {
  lastTwelve: string;
  /** Rendimento da carteira em reais hoje, para simular ("8.50"). */
  yearlyPct: string | null;
  hidden: boolean;
}) {
  const { state } = useResource(loadBills);
  if (state.kind !== "ready" || state.data.bills.length === 0) return null;
  return (
    <Bills
      {...state.data}
      perMonth={divideMoney(lastTwelve, 12)}
      yearlyPct={yearlyPct}
      hidden={hidden}
    />
  );
}

const SHOWN = 8;

export function Bills({
  bills,
  fixed,
  perMonth,
  yearlyPct = null,
  hidden,
}: {
  bills: Bill[];
  fixed: boolean;
  perMonth: string;
  yearlyPct?: string | null;
  hidden: boolean;
}) {
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  const rows = coveredBills(bills, perMonth);
  const paid = rows.filter((row) => row.state === "paid").length;
  return (
    <section aria-labelledby="contas-pagas" className={CARD}>
      <div>
        <h2 id="contas-pagas" className={CARD_TITLE}>
          Contas que os proventos já pagam
        </h2>
        <p className={SUBTITLE}>
          Seus proventos em reais dão {money(perMonth)} por mês, na média dos 12 meses fechados.{" "}
          {fixed
            ? "As contas são os seus gastos recorrentes, da mais barata para a mais cara."
            : "Sem gastos recorrentes cadastrados, vale o gasto médio de cada categoria."}
        </p>
      </div>
      {!hidden && (
        <p className="font-medium">
          {paid === 0
            ? "Ainda não pagam nenhuma conta inteira."
            : `Já pagam ${paid} de ${count(rows.length, "conta")}, que somam ${money(sumMoney(rows.slice(0, paid).map((r) => r.amount)))} por mês.`}
        </p>
      )}
      <ul className="divide-line divide-y text-sm">
        {rows.slice(0, SHOWN).map((row) => (
          <li key={row.id} className="flex justify-between gap-3 py-2">
            <span className="min-w-0 break-words">
              {row.name}
              {!hidden && (
                <span
                  className={`block text-xs ${row.state === "paid" ? "text-gain" : "text-muted"}`}
                >
                  {row.state === "paid"
                    ? "✓ paga"
                    : row.state === "part"
                      ? `faltam ${money(row.missing)}`
                      : "ainda não"}
                </span>
              )}
            </span>
            <span className="tabular-nums">{money(row.amount)}</span>
          </li>
        ))}
      </ul>
      {rows.length > SHOWN && (
        <p className="text-muted text-xs">E mais {count(rows.length - SHOWN, "conta")}.</p>
      )}
      {!hidden && (
        <WhatIfBill
          key={yearlyPct ?? "sem"}
          rows={rows}
          perMonth={perMonth}
          yearlyPct={yearlyPct}
        />
      )}
      <Link href="/financas" className={BTN_LINK}>
        Ver Finanças
      </Link>
    </section>
  );
}
