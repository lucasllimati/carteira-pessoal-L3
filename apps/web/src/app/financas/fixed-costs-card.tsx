import { CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import { subtractMoney, toCents } from "@/lib/decimal";
import type { FixedCosts } from "@/lib/fixed-costs";
import { formatMoney, formatMonthLong, formatShare } from "@/lib/format";
import { count } from "@/lib/plural";

/** O mês que já estava comprometido antes de começar (os recorrentes) e o resto, variável. */
export function FixedCostsCard({
  costs,
  month,
  hidden,
}: {
  costs: FixedCosts;
  month: string;
  hidden: boolean;
}) {
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  const change = costs.yearAgo === null ? null : subtractMoney(costs.fixed, costs.yearAgo);
  return (
    <section aria-labelledby="fin-fixos" className={CARD}>
      <div>
        <h2 id="fin-fixos" className={CARD_TITLE}>
          Gastos fixos e variáveis
        </h2>
        <p className={SUBTITLE}>
          O que já estava comprometido antes de {formatMonthLong(month)} começar, pelos seus
          lançamentos recorrentes.
        </p>
      </div>
      {costs.bills.length === 0 ? (
        <p className="text-muted text-sm">
          Nenhum gasto recorrente cai neste mês. Cadastre aluguel, internet e assinaturas em
          Recorrentes, na aba Lançamentos.
        </p>
      ) : (
        <>
          <dl className="grid grid-cols-2 gap-4 text-sm sm:grid-cols-3">
            <div>
              <dt className="text-muted">Fixo</dt>
              <dd className="text-xl font-semibold tabular-nums">{money(costs.fixed)}</dd>
              {costs.shareOfIncome !== null && (
                <dd className="text-muted text-xs">
                  {formatShare(costs.shareOfIncome, hidden)} da sua renda média
                </dd>
              )}
            </div>
            <div>
              <dt className="text-muted">Variável</dt>
              <dd className="text-xl font-semibold tabular-nums">
                {costs.variable === null ? "—" : money(costs.variable)}
              </dd>
              {costs.variable === null && (
                <dd className="text-muted text-xs">só com o mês fechado e os gastos lançados</dd>
              )}
            </div>
            {change !== null && (
              <div>
                <dt className="text-muted">Fixo, um ano antes</dt>
                <dd className="text-xl font-semibold tabular-nums">
                  {money(costs.yearAgo ?? "0")}
                </dd>
                {!hidden && toCents(change) !== BigInt(0) && (
                  <dd className="text-muted text-xs">
                    {change.startsWith("-")
                      ? `${money(change.slice(1))} a menos agora`
                      : `${money(change)} a mais agora`}
                  </dd>
                )}
              </div>
            )}
          </dl>
          <details>
            <summary className="text-brand flex min-h-11 cursor-pointer items-center text-sm font-medium">
              Ver {count(costs.bills.length, "conta fixa", "contas fixas")}
            </summary>
            <ul className="divide-line divide-y text-sm">
              {costs.bills.map((bill) => (
                <li key={bill.id} className="flex justify-between gap-3 py-2">
                  <span className="min-w-0 break-words">{bill.name}</span>
                  <span className="tabular-nums">{money(bill.amount)}</span>
                </li>
              ))}
            </ul>
          </details>
          <p className="text-muted text-xs">
            Vale o valor de hoje de cada recorrente, também no ano anterior: reajuste não aparece
            como mudança, só conta que entrou ou saiu.
          </p>
        </>
      )}
    </section>
  );
}
