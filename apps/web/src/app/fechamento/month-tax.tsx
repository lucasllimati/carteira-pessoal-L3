"use client";

import Link from "next/link";

import { LoadError } from "@/components/load-error";
import { usePortfolio } from "@/components/portfolio-provider";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { whenFree } from "@/lib/when-free";
import type { DarfStatus } from "@/lib/api";
import { formatDate, formatMoney, formatMonthLong } from "@/lib/format";

const STATUS: Record<DarfStatus, string> = {
  nothing_due: "Nada a pagar",
  due: "A pagar",
  overdue: "Atrasado",
  paid: "Pago",
  paid_partial: "Pago em parte",
};

/** O servidor faz um relatório por pessoa: com outro no ar, espera a vez. */
const loadTax = () => whenFree(api.getMonthlyTax);

/** O imposto da bolsa no mês escolhido e a situação do DARF. */
export function MonthTax({ month, hidden }: { month: string; hidden: boolean }) {
  const tax = useResource(loadTax);
  const { portfolios, activePortfolioId } = usePortfolio();
  // O imposto é sempre da principal; em outra carteira, o título precisa dizer.
  const elsewhere = portfolios.some((item) => item.id === activePortfolioId && !item.is_main);
  const found =
    tax.state.kind === "ready" ? tax.state.data.months.find((m) => m.month === month) : undefined;
  const owes = found?.due_date != null;

  return (
    <section aria-labelledby="fech-imposto" className="flex flex-col gap-3">
      <h2 id="fech-imposto" className="font-display text-lg font-semibold">
        Imposto do mês{elsewhere ? " (carteira principal)" : ""}
      </h2>
      {tax.state.kind === "loading" ? (
        <div role="status" className="bg-surface h-16 animate-pulse rounded-2xl">
          <span className="sr-only">Calculando o imposto…</span>
        </div>
      ) : tax.state.kind === "error" ? (
        <LoadError message={tax.state.message} onRetry={tax.reload} />
      ) : !found ? (
        <p className="text-muted text-sm">Nenhuma venda na bolsa em {formatMonthLong(month)}.</p>
      ) : (
        <p className="bg-surface rounded-2xl p-4 text-sm">
          {owes ? (
            <>
              DARF de{" "}
              <strong className="tabular-nums">{formatMoney(found.darf, "BRL", hidden)}</strong>,
              vence em {formatDate(found.due_date!)}
              {found.status ? ` · ${STATUS[found.status]}` : ""}.
            </>
          ) : (
            "Houve venda, sem DARF a pagar."
          )}{" "}
          {found.uncertain && <strong>O valor pode mudar: falta o custo de alguma venda. </strong>}
          <Link href="/imposto" className="text-brand underline print:hidden">
            Ver a apuração
          </Link>
        </p>
      )}
    </section>
  );
}
