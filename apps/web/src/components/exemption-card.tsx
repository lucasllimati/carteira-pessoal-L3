"use client";

import Link from "next/link";

import { compareDecimal } from "@/lib/analysis";
import { formatMoney } from "@/lib/format";
import type { Thermometer } from "@/lib/tax";

import { useStockExemption } from "./darf-attention";
import { usePortfolio } from "./portfolio-provider";
import { BTN_LINK } from "./ui";

/** Visão geral: quanto ainda cabe na isenção. Só aparece no mês em que houve venda de ações. */
export function ExemptionCard() {
  const gauge = useStockExemption();
  const { hidden } = usePortfolio();
  if (!gauge) return null;
  return <ExemptionNote gauge={gauge} hidden={hidden} />;
}

export function ExemptionNote({ gauge, hidden }: { gauge: Thermometer; hidden: boolean }) {
  if (compareDecimal(gauge.sales, "0") <= 0) return null;
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  return (
    <section
      aria-labelledby="isencao-mes"
      className="bg-surface flex flex-wrap items-center justify-between gap-3 rounded-2xl p-5 text-sm"
    >
      <div className="flex max-w-prose flex-col gap-1">
        <h2 id="isencao-mes" className="font-semibold">
          Vendas de ações neste mês
        </h2>
        {hidden ? (
          <p>Valores ocultos.</p>
        ) : gauge.exceeded ? (
          <p>
            Somam <strong>{money(gauge.sales)}</strong> e passaram do limite de {money(gauge.limit)}
            : o lucro delas é tributável.
          </p>
        ) : (
          <p>
            Somam {money(gauge.sales)}. Ainda cabem <strong>{money(gauge.remaining)}</strong> com o
            lucro isento.
          </p>
        )}
        <p className="text-muted text-xs">
          Só ações, na carteira principal. FII, ETF, BDR e day trade não têm essa isenção. Confira
          com um contador; regras podem mudar.
        </p>
      </div>
      <Link href="/imposto" className={BTN_LINK}>
        Ver o imposto
      </Link>
    </section>
  );
}
