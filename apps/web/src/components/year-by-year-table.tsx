"use client";

import Link from "next/link";

import { SignedMoney } from "@/components/finance";
import type { CurrencyCode } from "@/lib/format";
import { formatDate, formatMoney } from "@/lib/format";
import type { YearRow } from "@/lib/year-by-year";

const TH = "px-3 py-2 font-medium whitespace-nowrap";
const TD = "px-3 py-2 text-right whitespace-nowrap tabular-nums";

/**
 * "Ano a ano" (plano 2026-12-11, 8.3): início + dinheiro novo + valorização = fim de cada
 * ano, com os proventos e o ganho do ano, a partir da mesma série do gráfico de evolução.
 * Tabela rolável de lado no celular; respeita "ocultar valores".
 */
export function YearByYearTable({
  rows,
  currency,
  hidden,
  reportLink,
}: {
  rows: YearRow[];
  currency: CurrencyCode;
  hidden: boolean;
  /** Só em reais e sem filtro de classe: o relatório anual é da bolsa inteira, em reais. */
  reportLink: boolean;
}) {
  if (rows.length === 0) return null;
  const money = (value: string) => formatMoney(value, currency, hidden);
  const signed = (value: string) => (
    <SignedMoney
      amount={value}
      currency={currency}
      hidden={hidden}
      gainLabel="ganho"
      lossLabel="perda"
    />
  );
  return (
    <div className="flex min-w-0 flex-col gap-2">
      <h3 id="ano-a-ano" className="font-display text-base font-semibold">
        Ano a ano
      </h3>
      <p className="text-muted text-sm">
        Início + dinheiro novo + resultado (preço + vendas) = fim. O ganho soma os proventos, que
        caem em dinheiro e não ficam no valor de mercado.
      </p>
      <div
        role="region"
        aria-label="Ano a ano (role para o lado para ver todas as colunas)"
        tabIndex={0}
        className="border-line focus-visible:outline-brand relative overflow-x-auto rounded-xl border focus-visible:outline-2"
      >
        <table aria-labelledby="ano-a-ano" className="w-full text-sm">
          <thead className="border-line text-muted border-b text-right">
            <tr>
              <th scope="col" className={`${TH} text-left`}>
                Ano
              </th>
              <th scope="col" className={TH}>
                Início
              </th>
              <th scope="col" className={TH}>
                Dinheiro novo
              </th>
              <th scope="col" className={TH}>
                Preço + vendas
              </th>
              <th scope="col" className={TH}>
                Proventos
              </th>
              <th scope="col" className={TH}>
                Ganho no ano
              </th>
              <th scope="col" className={TH}>
                Fim
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.year} className="border-line border-b last:border-b-0">
                <th scope="row" className={`${TH} text-left`}>
                  {row.year}
                  {row.partial && <span className="text-muted block text-xs">até hoje</span>}
                </th>
                <td className={TD}>{money(row.start)}</td>
                <td className={TD}>{money(row.newMoney)}</td>
                <td className={TD}>{signed(row.result)}</td>
                <td className={TD}>{money(row.income)}</td>
                <td className={TD}>{signed(row.gain)}</td>
                <td className={TD}>
                  {money(row.end)}
                  <span className="text-muted block text-xs">{formatDate(row.endDate)}</span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {reportLink && (
        <Link
          href="/relatorio-anual"
          className="text-brand focus-visible:outline-brand self-start rounded text-sm font-medium underline underline-offset-2 focus-visible:outline-2"
        >
          Ver o relatório de um ano, com rentabilidade, proventos por ativo e DARF
        </Link>
      )}
    </div>
  );
}
