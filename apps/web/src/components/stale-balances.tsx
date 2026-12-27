import Link from "next/link";

import type { Holding } from "@/lib/api";
import { todayIso } from "@/lib/forms";
import { BTN_PRIMARY } from "./ui";
import { STALE_AFTER_DAYS, staleHoldings } from "@/lib/holdings";

/**
 * Aviso de saldo desatualizado: sem o saldo do mês, o rendimento e a comparação com o
 * CDI ficam parados. Com `onOpen`, cada nome abre o investimento para atualizar ali.
 */
export function StaleBalances({
  holdings,
  onOpen,
  onFill,
}: {
  holdings: Holding[];
  onOpen?: (holding: Holding) => void;
  /** Abre a conferência dos saldos que o app já sabe calcular. */
  onFill?: () => void;
}) {
  const stale = staleHoldings(holdings, todayIso());
  if (stale.length === 0) return null;
  const shown = stale.slice(0, 4);
  return (
    <section
      aria-labelledby="saldos-desatualizados"
      className="bg-warn-bg text-warn-ink flex flex-col gap-2 rounded-2xl p-4 text-sm"
    >
      <h2 id="saldos-desatualizados" className="font-semibold">
        {stale.length === 1
          ? "1 investimento sem saldo atualizado"
          : `${stale.length} investimentos sem saldo atualizado`}
      </h2>
      <p>
        Informe o saldo de hoje (veja no app do banco) para o rendimento e a comparação com o CDI
        não ficarem parados. Conta como desatualizado depois de {STALE_AFTER_DAYS} dias.
      </p>
      <ul className="flex flex-wrap gap-2">
        {shown.map((holding) => (
          <li key={holding.id}>
            {onOpen ? (
              <button
                type="button"
                onClick={() => onOpen(holding)}
                className="bg-surface text-ink focus-visible:outline-brand rounded-full px-3 py-1.5 font-medium focus-visible:outline-2"
              >
                {holding.name}
              </button>
            ) : (
              <span className="bg-surface text-ink inline-block rounded-full px-3 py-1.5 font-medium">
                {holding.name}
              </span>
            )}
          </li>
        ))}
        {stale.length > shown.length && (
          <li className="self-center">e mais {stale.length - shown.length}</li>
        )}
      </ul>
      {onFill && (
        <button type="button" onClick={onFill} className={`${BTN_PRIMARY} self-start`}>
          Preencher com o que o app sabe
        </button>
      )}
      {!onOpen && (
        <Link href="/renda-fixa" className="self-start font-semibold underline underline-offset-4">
          Atualizar em Renda fixa e outros
        </Link>
      )}
    </section>
  );
}
