"use client";

import { useMoneyView } from "@/components/use-money-view";
import { MoneyFilter } from "@/components/currency-switch";
import { sharedFinanceInReais } from "@/lib/in-reais";
import { useCallback, useState } from "react";

import { StatRow } from "@/components/charts/stat-row";
import { SignedMoney } from "@/components/finance";
import { LoadError } from "@/components/load-error";
import { usePortfolio } from "@/components/portfolio-provider";
import { CARD, CARD_TITLE, FIELD_BASE, LABEL } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { financeCategories } from "@/lib/family";
import { currentMonth, monthResult, shiftMonth } from "@/lib/finance";
import type { CurrencyCode } from "@/lib/format";
import { formatMoney, formatMonthLong } from "@/lib/format";

const MONTHS = 12;

/** Totais de Finanças de outra pessoa (ADR 0026). Cada mês aberto conta como uma abertura. */
export function SharedFinanceView({ shareId }: { shareId: string }) {
  const [month, setMonth] = useState(currentMonth);
  const load = useCallback(() => api.getSharedFinance(shareId, month), [shareId, month]);
  const { state, reload } = useResource(load);
  const months = Array.from({ length: MONTHS }, (_, i) => shiftMonth(currentMonth(), -i));

  return (
    <div className="flex flex-col gap-5">
      <label className={`${LABEL} self-start`}>
        Mês
        <select
          value={month}
          onChange={(event) => setMonth(event.target.value)}
          disabled={state.kind === "loading"}
          className={FIELD_BASE}
        >
          {months.map((item) => (
            <option key={item} value={item}>
              {formatMonthLong(item)}
            </option>
          ))}
        </select>
      </label>
      {state.kind === "loading" && (
        <div role="status" aria-label="Carregando Finanças" className="animate-pulse">
          <div className="bg-surface h-72 rounded-2xl" />
        </div>
      )}
      {state.kind === "error" && <LoadError message={state.message} onRetry={reload} />}
      {state.kind === "ready" && <Totals data={state.data} />}
    </div>
  );
}

function Totals({ data: raw }: { data: api.SharedFinance }) {
  const { hidden } = usePortfolio();
  const currencies = [
    ...new Set([...raw.balances, ...raw.flows].map((item) => item.currency)),
  ].sort();
  const view = useMoneyView(currencies);
  const { currency, rate } = view;
  const data = rate ? sharedFinanceInReais(raw, rate) : raw;
  if (currencies.length === 0) {
    return <p className={`${CARD} text-muted text-sm`}>Esta pessoa ainda não usa Finanças.</p>;
  }
  const balance = data.balances.find((item) => item.currency === currency);
  const result = monthResult(data.flows, data.month, currency);
  const money = (value: string) => formatMoney(value, currency, hidden);
  return (
    <>
      <MoneyFilter view={view} />
      <div className={CARD}>
        <StatRow
          stats={[
            { label: "Em contas hoje", value: balance ? money(balance.cash) : "—" },
            { label: "Cartões hoje", value: balance ? money(balance.cards) : "—" },
            { label: "Entrou no mês", value: result ? money(result.income) : "—" },
            { label: "Saiu no mês", value: result ? money(result.expense) : "—" },
          ]}
        />
        {result && (
          <p className="text-sm">
            {result.net.startsWith("-") ? "Faltou" : "Sobrou"} no mês:{" "}
            <SignedMoney
              amount={result.net}
              currency={currency}
              hidden={hidden}
              gainLabel="sobrou"
              lossLabel="faltou"
            />
          </p>
        )}
      </div>
      <Categories title="Gastos por categoria" kind="expense" data={data} currency={currency} />
      <Categories title="Receitas por categoria" kind="income" data={data} currency={currency} />
    </>
  );
}

export function Categories({
  title,
  kind,
  data,
  currency,
}: {
  title: string;
  kind: "expense" | "income";
  data: api.SharedFinance;
  currency: CurrencyCode;
}) {
  const { hidden } = usePortfolio();
  const rows = financeCategories(data.categories, kind, currency);
  const id = `financas-${kind}`;
  return (
    <section aria-labelledby={id} className={CARD}>
      <h2 id={id} className={CARD_TITLE}>
        {title}
      </h2>
      {rows.length === 0 ? (
        <p className="text-muted text-sm">Nada neste mês.</p>
      ) : (
        <ul className="flex flex-col gap-3">
          {rows.map((row) => (
            <li key={row.key} className="flex flex-col gap-1 text-sm">
              <p className="flex items-baseline justify-between gap-3">
                <span className="min-w-0 font-semibold break-words">{row.label}</span>
                <span className="tabular-nums">{formatMoney(row.total, currency, hidden)}</span>
              </p>
              <span aria-hidden="true" className="bg-mist h-1.5 rounded-full">
                <span
                  className="bg-brand block h-full rounded-full"
                  style={{ width: `${hidden ? 0 : row.width}%` }}
                />
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
