"use client";

import { useState } from "react";

import { ROW_LINK } from "@/components/ui";
import type { FinanceTransaction } from "@/lib/api";
import type { FinanceCategory } from "@/lib/finance";
import { formatMoney } from "@/lib/format";
import { payees } from "@/lib/payees";
import { count } from "@/lib/plural";

const TOP = 8;

/** Para quem foi o dinheiro, no que a lista mostra (mês, ano, conta ou busca). */
export function PayeeRanking({
  items,
  categories,
  hidden,
}: {
  items: FinanceTransaction[];
  categories: FinanceCategory[];
  hidden: boolean;
}) {
  const [all, setAll] = useState(false);
  const rows = payees(items, new Set(categories.filter((c) => c.neutral).map((c) => c.id)));
  if (rows.length < 2) return null;
  const shown = all ? rows : rows.slice(0, TOP);
  return (
    <details className="bg-surface rounded-2xl px-5 py-3 text-sm sm:px-6">
      <summary className="focus-visible:outline-brand min-h-11 cursor-pointer py-2.5 font-semibold focus-visible:outline-2">
        Para quem foi o dinheiro
      </summary>
      <p className="text-muted pb-3">
        Seus gastos somados por loja ou pessoa. A fatura do cartão e o dinheiro guardado ficam de
        fora.
      </p>
      <ol className="flex flex-col gap-2.5 pb-2">
        {shown.map((row) => (
          <li key={row.key} className="flex flex-col gap-1">
            <div className="flex items-baseline justify-between gap-3">
              <span className="min-w-0 break-words">
                {row.name}
                {row.count > 1 && (
                  <span className="text-muted"> · {count(row.count, "vez", "vezes")}</span>
                )}
              </span>
              <span className="shrink-0 font-medium tabular-nums">
                {formatMoney(row.total, row.currency, hidden)}
              </span>
            </div>
            <div aria-hidden="true" className="bg-mist h-2 overflow-hidden rounded-full">
              <div
                className="bg-series-1 h-full rounded-full"
                style={{ width: `${hidden ? 0 : row.width}%` }}
              />
            </div>
          </li>
        ))}
      </ol>
      {rows.length > TOP && (
        <button type="button" onClick={() => setAll(!all)} className={`${ROW_LINK} -ml-3`}>
          {all ? "Ver só os maiores" : `Ver todos (${rows.length})`}
        </button>
      )}
    </details>
  );
}
