"use client";

import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import type { Holding } from "@/lib/api";
import { formatMoney, formatShare } from "@/lib/format";
import { byInstitution } from "@/lib/institutions";

/** Onde está o dinheiro em reais: contas e investimentos somados por instituição. */
export function InstitutionCard({ holdings, hidden }: { holdings: Holding[]; hidden: boolean }) {
  const accounts = useResource(api.listFinanceAccounts);
  const rows = byInstitution(holdings, accounts.state.kind === "ready" ? accounts.state.data : []);
  if (rows.length === 0) return null;
  // Oculto, a ordem por valor e a parte de cada um entregariam quanto há em cada lugar.
  const shown = hidden ? [...rows].sort((a, b) => a.name.localeCompare(b.name, "pt-BR")) : rows;

  return (
    <section
      id="instituicoes"
      aria-labelledby="instituicoes-titulo"
      className="bg-surface flex scroll-mt-24 flex-col gap-4 rounded-2xl p-5 sm:p-6"
    >
      <div>
        <h2 id="instituicoes-titulo" className="font-display text-lg font-semibold">
          Onde está o dinheiro
        </h2>
        <p className="text-muted max-w-prose text-sm">
          Contas e investimentos em reais somados por instituição (cartões, dívidas e o que está em
          dólar ficam de fora). Para a garantia do FGC, veja a tela de renda fixa.
        </p>
      </div>
      <ul className="divide-line divide-y">
        {shown.map((row) => (
          <li key={row.name} className="flex flex-col gap-1 py-3 text-sm">
            <div className="flex items-baseline justify-between gap-3">
              <span className="font-semibold">{row.name}</span>
              <span className="tabular-nums">
                {formatMoney(row.total, "BRL", hidden)}
                {row.share !== null && !hidden && (
                  <span className="text-muted ml-2">{formatShare(row.share)}</span>
                )}
              </span>
            </div>
            <p className="text-muted text-xs">{row.parts.map((part) => part.label).join(", ")}</p>
          </li>
        ))}
      </ul>
    </section>
  );
}
