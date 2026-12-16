"use client";

import Link from "next/link";

import { BTN_SECONDARY } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { incomeAfter, incomeText, type TradeChange } from "@/lib/edit-effect";
import { formatDate } from "@/lib/format";

/** Depois de salvar uma compra ou venda: o que foi refeito dali para frente e o que, nos
 * proventos, ainda pede conferência. Sem valores (vale com eles ocultos). */
export function EditEffect({ change }: { change: TradeChange }) {
  const income = useResource(api.getIncome);
  return (
    <section
      role="status"
      className="bg-mist flex flex-wrap items-center justify-between gap-3 rounded-2xl p-4 text-sm"
    >
      <div className="max-w-prose">
        <p className="font-semibold">
          {change.tickers.join(" e ")}: tudo refeito desde {formatDate(change.since)}
        </p>
        <p className="text-muted">
          Posições, aportes, Visão geral, Patrimônio e Fechamento do mês já usam o valor novo.{" "}
          {income.state.kind === "ready" &&
            incomeText(incomeAfter(change, income.state.data.events))}
        </p>
      </div>
      <Link href="/proventos?conferir=1" className={BTN_SECONDARY}>
        Conferir os proventos
      </Link>
    </section>
  );
}
