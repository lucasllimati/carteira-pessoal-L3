"use client";

import { useState } from "react";

import { MoneyInput } from "@/components/number-input";
import { CARD, CARD_TITLE, FIELD, LABEL, NOTICE, SUBTITLE } from "@/components/ui";
import type { Loan } from "@/lib/api";
import { subtractMoney } from "@/lib/decimal";
import { formatMoney } from "@/lib/format";
import { parseDecimalInput } from "@/lib/forms";
import { compareOrders, firstInLine, openLoans } from "@/lib/loan-order";
import { duration } from "@/lib/loans";

/** Com duas dívidas ou mais: qual recebe primeiro o que sobra no mês. */
export function LoanOrderCard({ loans, hidden }: { loans: Loan[]; hidden: boolean }) {
  const [extra, setExtra] = useState("200");
  if (hidden || openLoans(loans).length < 2) return null;
  const spare = parseDecimalInput(extra, 2);
  const found = spare === null ? null : compareOrders(loans, spare);
  const money = (value: string) => formatMoney(value, "BRL");
  const names = {
    rate: firstInLine(loans, "rate")?.name ?? "",
    size: firstInLine(loans, "size")?.name ?? "",
  };
  const saved = found && subtractMoney(found.size.interest, found.rate.interest);
  return (
    <section aria-labelledby="ordem-dividas" className={CARD}>
      <div>
        <h2 id="ordem-dividas" className={CARD_TITLE}>
          Qual dívida pagar primeiro?
        </h2>
        <p className={SUBTITLE}>
          As parcelas seguem normais, e o que sobra vai todo para uma dívida só. Quando ela acaba, a
          parcela dela passa para a próxima.
        </p>
      </div>
      <label className={`${LABEL} max-w-60`}>
        Quanto sobra por mês (R$)
        <MoneyInput value={extra} onChange={(e) => setExtra(e.target.value)} className={FIELD} />
      </label>
      {found === null ? (
        <p role="status" className="text-muted text-sm">
          {spare === null
            ? "Escreva quanto sobra por mês."
            : "Uma das parcelas não paga nem os juros: confira os dados dela."}
        </p>
      ) : (
        <>
          <p role="status" className={NOTICE}>
            {names.rate === names.size ? (
              <>
                Comece por <strong>{names.rate}</strong>: é a de juros mais altos e também a menor.
              </>
            ) : saved === null || !(Number(saved) > 0) ? (
              <>As duas ordens custam o mesmo: comece pela que preferir.</>
            ) : (
              <>
                Começar por <strong>{names.rate}</strong> é o mais barato. Começar por{" "}
                <strong>{names.size}</strong> acaba com uma dívida mais cedo, mas custa{" "}
                {money(saved ?? "0.00")} a mais de juros.
              </>
            )}
          </p>
          <div
            tabIndex={0}
            role="region"
            aria-label="Comparação das ordens de pagamento"
            className="focus-visible:outline-brand relative overflow-x-auto rounded-lg focus-visible:outline-2"
          >
            <table className="w-full text-sm tabular-nums">
              <thead className="text-muted text-xs">
                <tr>
                  <th scope="col" className="py-2 text-left font-medium">
                    Ordem
                  </th>
                  <th scope="col" className="py-2 pl-3 text-right font-medium">
                    Livre em
                  </th>
                  <th scope="col" className="py-2 pl-3 text-right font-medium">
                    Juros até lá
                  </th>
                </tr>
              </thead>
              <tbody className="divide-line divide-y">
                {(
                  [
                    ["rate", "Juros mais altos primeiro", found.rate],
                    ["size", "Menor dívida primeiro", found.size],
                    ["none", "Só as parcelas", found.none],
                  ] as const
                ).map(([key, label, result]) => (
                  <tr key={key}>
                    <th scope="row" className="py-2.5 text-left font-medium">
                      {label}
                      <span className="text-muted block text-xs font-normal">
                        {result.finished
                          .map((item) => `${item.name} em ${duration(item.month)}`)
                          .join(" · ")}
                      </span>
                    </th>
                    <td className="py-2.5 pl-3 text-right">{duration(result.months)}</td>
                    <td className="py-2.5 pl-3 text-right">{money(result.interest)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
      <p className="text-muted text-sm">
        Conta pelo saldo e pelos juros do contrato; seguro e tarifa ficam fora. Antes de adiantar,
        guarde uma reserva: sem ela, um imprevisto vira dívida nova. Para comparar com investir, use
        “Vale adiantar?” em cada dívida.
      </p>
    </section>
  );
}
