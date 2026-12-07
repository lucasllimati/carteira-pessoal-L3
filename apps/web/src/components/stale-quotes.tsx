import type { Position } from "@/lib/api";
import { todayIso } from "@/lib/forms";
import { QUOTE_STALE_AFTER_DAYS, staleQuotes } from "@/lib/stale-quotes";

/** Aviso de cotação parada: o valor de mercado desses ativos não reflete o preço de hoje. */
export function StaleQuotes({ positions }: { positions: Position[] }) {
  const stale = staleQuotes(positions, todayIso());
  if (stale.length === 0) return null;
  const shown = stale.slice(0, 6);
  return (
    <section
      aria-labelledby="cotacoes-desatualizadas"
      className="bg-warn-bg text-warn-ink flex flex-col gap-2 rounded-2xl p-4 text-sm"
    >
      <h2 id="cotacoes-desatualizadas" className="font-semibold">
        {stale.length === 1
          ? "1 ativo com cotação desatualizada"
          : `${stale.length} ativos com cotação desatualizada`}
      </h2>
      <p>
        A última cotação tem mais de {QUOTE_STALE_AFTER_DAYS} dias, então o valor de mercado deles
        pode estar diferente do real. Costuma ser ativo deslistado, ticker trocado ou fonte de
        cotação fora do ar.
      </p>
      <ul className="flex flex-wrap gap-2">
        {shown.map((position) => (
          <li
            key={position.ticker}
            className="bg-surface text-ink rounded-full px-3 py-1.5 font-medium"
          >
            {position.ticker}
          </li>
        ))}
        {stale.length > shown.length && (
          <li className="self-center">e mais {stale.length - shown.length}</li>
        )}
      </ul>
    </section>
  );
}
