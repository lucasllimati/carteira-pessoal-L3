"use client";

import { useResource } from "@/components/use-resource";
import { CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import * as api from "@/lib/api";
import type { FinanceCategory } from "@/lib/finance";
import { formatMoney } from "@/lib/format";
import { count } from "@/lib/plural";
import { type YearlyCost, yearlyCosts, yearlyTotal } from "@/lib/yearly-cost";

/** Assinaturas e outras contas que se repetem, com o custo por ano. Um extra: se falhar, some. */
export function YearlyCostsCard({
  month,
  categories,
  accounts,
  found,
  hidden,
}: {
  month: string;
  categories: FinanceCategory[];
  accounts: api.FinanceAccount[];
  found: api.RecurringSuggestion[];
  hidden: boolean;
}) {
  const { state } = useResource(api.listRecurring);
  if (state.kind !== "ready") return null;
  const brl = new Set(accounts.filter((a) => a.currency === "BRL").map((a) => a.id));
  return (
    <YearlyCosts
      rows={yearlyCosts(state.data, found, { categories, accounts: brl, month })}
      hidden={hidden}
    />
  );
}

export function YearlyCosts({ rows, hidden }: { rows: YearlyCost[]; hidden: boolean }) {
  if (rows.length === 0) return null;
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  const subscriptions = rows.filter((r) => r.subscription);
  const others = rows.filter((r) => !r.subscription);
  return (
    <section aria-labelledby="custo-ano" className={CARD}>
      <div>
        <h2 id="custo-ano" className={CARD_TITLE}>
          {subscriptions.length > 0
            ? `Suas assinaturas custam ${money(yearlyTotal(subscriptions))} por ano`
            : `O que se repete custa ${money(yearlyTotal(others))} por ano`}
        </h2>
        <p className={SUBTITLE}>
          O valor de hoje vezes as cobranças de um ano. “Achado no extrato” ainda não está
          cadastrado como recorrente.
        </p>
      </div>
      {subscriptions.length > 0 && <Rows rows={subscriptions} money={money} />}
      {others.length > 0 &&
        (subscriptions.length === 0 ? (
          <Rows rows={others} money={money} />
        ) : (
          <details>
            <summary className="text-brand flex min-h-11 cursor-pointer items-center text-sm font-medium">
              Outras: {count(others.length, "conta que se repete", "contas que se repetem")}:{" "}
              {money(yearlyTotal(others))} por ano
            </summary>
            <Rows rows={others} money={money} />
          </details>
        ))}
    </section>
  );
}

const often = (every: number) =>
  every === 1 ? "por mês" : every === 12 ? "por ano" : `a cada ${every} meses`;

function Rows({ rows, money }: { rows: YearlyCost[]; money: (value: string) => string }) {
  return (
    <ul className="divide-line divide-y text-sm">
      {rows.map((row) => (
        <li key={row.key} className="flex items-baseline justify-between gap-4 py-2.5">
          <span className="min-w-0 break-words">
            <span className="font-medium">{row.name}</span>
            <span className="text-muted block">
              {money(row.amount)} {often(row.every)}
              {row.found && " · achado no extrato"}
            </span>
          </span>
          <span className="shrink-0 text-right font-medium tabular-nums">
            {money(row.yearly)}
            <span className="sr-only"> por ano</span>
          </span>
        </li>
      ))}
    </ul>
  );
}
