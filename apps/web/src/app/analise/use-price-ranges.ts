"use client";

import { useCallback } from "react";

import { useScopedResource } from "@/components/use-scoped-resource";
import type { PriceRanges } from "@/lib/api";
import { priceRangesIn } from "@/lib/both-currencies";
import type { CurrencyCode } from "@/lib/format";

/**
 * A faixa de preço e o gráfico do período dos ativos abertos e acompanhados: uma busca só para
 * Oportunidades e Acompanhar, que ficam na mesma aba. Sem `asked`, nada é pedido.
 */
export function usePriceRanges(currency: CurrencyCode | null, asked: boolean) {
  const load = useCallback(
    (): Promise<PriceRanges> =>
      asked
        ? priceRangesIn(currency)
        : Promise.resolve({ currency: currency ?? "BRL", quotes_requested: false, items: [] }),
    [currency, asked],
  );
  // Trocar de moeda ou ligar as cotações não pode mostrar a faixa (ou a falta dela) de antes.
  return useScopedResource(load, `${currency} ${asked}`);
}
