"use client";

import Link from "next/link";

import { SignedMoney } from "@/components/finance";
import { BudgetIcon } from "@/components/icons";
import { LoadError } from "@/components/load-error";
import { useResource, type Resource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { categoryBars, monthResult, topSpending } from "@/lib/finance";
import { formatMoney, formatMonthLong } from "@/lib/format";

/**
 * "Este mês" da Visão geral, em reais: quanto entrou, quanto saiu e o que sobrou (sem
 * transferências nem "Para terceiros", como no resumo de Finanças) e as três categorias
 * com mais gasto. Só aparece com conta ativa em Finanças.
 */
export function ThisMonthCard({
  hidden,
  finance,
}: {
  hidden: boolean;
  finance: { state: Resource<api.FinanceSummary>; reload: () => Promise<void> };
}) {
  const categories = useResource(api.listFinanceCategories);

  if (finance.state.kind === "loading") {
    return (
      <div role="status" className="bg-surface h-28 animate-pulse rounded-2xl">
        <span className="sr-only">Carregando o mês…</span>
      </div>
    );
  }
  if (finance.state.kind === "error") {
    return (
      <LoadError
        message={`O mês em Finanças não carregou: ${finance.state.message}`}
        onRetry={finance.reload}
      />
    );
  }
  const data = finance.state.data;
  if (!data.accounts.some((a) => !a.archived)) return null;
  const result = monthResult(data.trend, data.month, "BRL");
  const top =
    categories.state.kind === "ready"
      ? topSpending(categoryBars(data.totals, categories.state.data, "expense", "BRL"))
      : [];

  return (
    <section aria-labelledby="este-mes" className="bg-surface flex flex-col gap-3 rounded-2xl p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="este-mes" className="flex items-center gap-2 font-semibold">
          <BudgetIcon className="text-brand size-5" />
          Este mês
          <span className="text-muted text-sm font-normal">{formatMonthLong(data.month)}</span>
        </h2>
        <Link
          href="/financas"
          className="text-brand inline-flex min-h-11 items-center text-sm font-medium underline-offset-4 hover:underline"
        >
          Abrir Finanças
        </Link>
      </div>
      {result === null ? (
        <p className="text-muted text-sm">Nenhum movimento em reais neste mês.</p>
      ) : (
        <dl className="grid grid-cols-3 gap-3">
          <div>
            <dt className="text-muted text-sm">Entrou</dt>
            <dd className="text-lg font-semibold tabular-nums">
              {formatMoney(result.income, "BRL", hidden)}
            </dd>
          </div>
          <div>
            <dt className="text-muted text-sm">Gastou</dt>
            <dd className="text-lg font-semibold tabular-nums">
              {formatMoney(result.expense, "BRL", hidden)}
            </dd>
          </div>
          <div>
            <dt className="text-muted text-sm">Sobrou</dt>
            <dd className="text-lg font-semibold tabular-nums">
              <SignedMoney
                amount={result.net}
                currency="BRL"
                hidden={hidden}
                gainLabel="sobrou"
                lossLabel="faltou"
              />
            </dd>
          </div>
        </dl>
      )}
      {top.length > 0 && (
        <p className="text-muted text-sm">
          Mais gasto em{" "}
          {top.map((bar, index) => (
            <span key={bar.key}>
              {index > 0 && (index === top.length - 1 ? " e " : ", ")}
              <span className="text-ink">{bar.label}</span> ({formatMoney(bar.total, "BRL", hidden)}
              )
            </span>
          ))}
          .
        </p>
      )}
    </section>
  );
}
