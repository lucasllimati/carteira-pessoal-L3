import type { Position } from "@/lib/api";
import type { CurrencyCode } from "@/lib/format";
import { count } from "@/lib/plural";

/**
 * Ao lado de um total: quantos ativos entram com o custo incompleto (bonificação ou
 * subscrição sem custo). O valor aplicado sai menor e o ganho, maior do que são.
 */
export function PendingCostNote({
  positions,
  currency,
}: {
  positions: Pick<Position, "currency" | "cost_pending">[];
  currency: CurrencyCode;
}) {
  const pending = positions.filter((p) => p.currency === currency && p.cost_pending).length;
  if (pending === 0) return null;
  return (
    <> Inclui {count(pending, "ativo")} com custo a informar: o ganho pode estar maior do que é.</>
  );
}
