"use client";

import { useState } from "react";

import type { Holding } from "@/lib/api";
import { formatDate, formatMoney } from "@/lib/format";

import { BTN_SECONDARY } from "./ui";

/** Valor de hoje pela cota que a CVM publica, com a opção de usá-lo como saldo. */
export function FundQuote({
  holding,
  hidden,
  quotes,
  onSave,
}: {
  holding: Holding;
  hidden: boolean;
  quotes: boolean;
  onSave: (value: string, day: string) => Promise<void>;
}) {
  const [busy, setBusy] = useState(false);
  const quote = holding.fund_quote;
  if (!holding.fund) return null;
  const current =
    quote && holding.as_of === quote.base_date && holding.current_value === quote.value;
  return (
    <section aria-labelledby="cota" className="bg-mist flex flex-col gap-2 rounded-2xl p-4 text-sm">
      <h3 id="cota" className="text-base font-semibold">
        Valor pela cota do fundo
      </h3>
      {quote ? (
        <>
          <p className="tabular-nums">
            <span className="text-lg font-semibold">{formatMoney(quote.value, "BRL", hidden)}</span>
            <span className="text-muted block text-xs">
              Cota de R$ {quote.quota.replace(".", ",")} em {formatDate(quote.base_date)} ×{" "}
              {hidden ? "••" : holding.fund.quotas.replace(".", ",")} cotas, antes do imposto.
              Fonte: CVM.
            </span>
          </p>
          {current ? (
            <p className="text-muted">Já é o saldo informado.</p>
          ) : (
            <button
              type="button"
              disabled={busy}
              onClick={async () => {
                setBusy(true);
                await onSave(quote.value, quote.base_date);
                setBusy(false);
              }}
              className={`${BTN_SECONDARY} self-start`}
            >
              {busy ? "Salvando…" : `Usar como saldo de ${formatDate(quote.base_date)}`}
            </button>
          )}
        </>
      ) : (
        <p className="text-muted">
          {quotes
            ? "A CVM não tem cota para este CNPJ. Confira se é o do fundo (ou da classe), e não o do banco. Fundo com várias subclasses fica sem valor."
            : "Ligue as cotações para buscar a cota na CVM."}
        </p>
      )}
    </section>
  );
}
