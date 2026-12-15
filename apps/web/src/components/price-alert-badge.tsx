"use client";

import { belowCeiling } from "@/lib/alerts";
import { todayIso } from "@/lib/forms";

import { usePortfolio } from "./portfolio-provider";

/**
 * Selo do item "Análise" no menu: quantos ativos da carteira estão no preço teto ou abaixo
 * dele (plano 2026-12-11, 8.5: a oportunidade vem até a pessoa). Usa as posições que o app
 * já carregou, então só aparece com as cotações ligadas e não faz pedido novo. Cotação
 * parada há mais de 7 dias não conta. Com os valores ocultos, some. Sem nenhum, mostra o
 * `fallback`.
 */
export function PriceAlertBadge({ fallback = null }: { fallback?: React.ReactNode }) {
  const { data, hidden, quotes } = usePortfolio();
  const count = quotes && data ? belowCeiling(data.positions, todayIso()).length : 0;
  if (hidden || count === 0) return fallback;
  return (
    <span
      title={
        count === 1 ? "1 ativo no preço teto ou abaixo" : `${count} ativos no preço teto ou abaixo`
      }
      className="bg-gain/15 text-ink grid min-w-[1.125rem] place-items-center rounded-full px-1 text-xs font-semibold"
    >
      <span aria-hidden="true">{count}</span>
      <span className="sr-only">
        {count === 1
          ? "1 ativo no preço teto ou abaixo dele"
          : `${count} ativos no preço teto ou abaixo dele`}
      </span>
    </span>
  );
}
