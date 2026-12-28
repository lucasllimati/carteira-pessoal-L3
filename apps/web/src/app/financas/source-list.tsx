"use client";

import Link from "next/link";

import { ROW_LINK } from "@/components/ui";
import { toCents } from "@/lib/decimal";
import { formatDate, formatMoney } from "@/lib/format";
import type { SourceUse } from "@/lib/funding";
import { count } from "@/lib/plural";

/** O caminho do dinheiro por escrito: cada entrada, os gastos que ela pagou e a sobra. */
export function SourceList({
  uses,
  hidden,
  onOrder,
}: {
  uses: SourceUse[];
  hidden: boolean;
  /** Mudar que renda paga primeiro; ausente com uma renda só. */
  onOrder?: () => void;
}) {
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  const some = (value: string) => toCents(value) !== BigInt(0);
  return (
    <section aria-labelledby="cada-entrada" className="border-line border-t pt-4">
      <div className="flex flex-wrap items-center justify-between gap-x-4">
        <h3 id="cada-entrada" className="font-semibold">
          O que cada entrada pagou
        </h3>
        {onOrder && (
          <button type="button" onClick={onOrder} className={ROW_LINK}>
            Mudar a ordem
          </button>
        )}
      </div>
      <p className="text-muted text-sm">
        O app usa primeiro os resgates e depois a ordem das rendas; a compra no cartão entra no mês
        em que a fatura vence. Para conferir ou trocar os gastos de cada uma, abra{" "}
        <Link
          href="/financas?aba=rendas"
          className="text-brand font-medium underline-offset-2 hover:underline"
        >
          Lançamentos por renda
        </Link>
        .
      </p>
      <ul className="divide-line mt-2 divide-y">
        {uses.map((use) => {
          const parts = [
            some(use.spent) && `gastos ${money(use.spent)}`,
            some(use.stored) && `guardado ${money(use.stored)}`,
            some(use.left) && `ficou na conta ${money(use.left)}`,
          ].filter(Boolean);
          return (
            <li key={use.key} className="py-3 text-sm">
              <div className="flex items-baseline justify-between gap-3">
                <span className="min-w-0 font-medium break-words">{use.name}</span>
                <span className="shrink-0 font-semibold tabular-nums">{money(use.total)}</span>
              </div>
              <p className="text-muted">
                {use.date && `${formatDate(use.date)} · `}
                {parts.join(" · ")}
              </p>
              {use.paid.length > 0 && (
                <details>
                  <summary className="text-brand focus-visible:outline-brand flex min-h-11 cursor-pointer items-center font-medium focus-visible:outline-2">
                    Ver {count(use.paid.length, "gasto", "gastos")}
                    <span className="sr-only"> de {use.name}</span>
                  </summary>
                  <ul className="flex flex-col gap-1.5">
                    {use.paid.map((paid) => (
                      <li key={paid.key} className="flex justify-between gap-3">
                        <span className="min-w-0 break-words">
                          {paid.name}
                          {paid.chosen && <span className="text-muted"> · você ligou</span>}
                        </span>
                        <span className="shrink-0 tabular-nums">{money(paid.amount)}</span>
                      </li>
                    ))}
                  </ul>
                </details>
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
