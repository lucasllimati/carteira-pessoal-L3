import { CARD, KPI_3, KPI_LABEL } from "@/components/ui";
import { formatMoney, isNegative } from "@/lib/format";
import type { Balance } from "@/lib/payables";

/** Os dois lados juntos, em reais: o que te devem, o que você deve e o que sobra. */
export function DebtsBalance({ balance, hidden }: { balance: Balance; hidden: boolean }) {
  const money = (value: string) => formatMoney(value.replace("-", ""), "BRL", hidden);
  const minus = isNegative(balance.net);
  return (
    <section aria-label="Os dois lados" className={CARD}>
      <dl className="grid grid-cols-2 gap-4 sm:grid-cols-3">
        <div>
          <dt className={KPI_LABEL}>Te devem</dt>
          <dd className={KPI_3}>{money(balance.receive)}</dd>
        </div>
        <div>
          <dt className={KPI_LABEL}>Você deve</dt>
          <dd className={KPI_3}>{money(balance.pay)}</dd>
        </div>
        <div>
          <dt className={KPI_LABEL}>{minus ? "No fim, você paga" : "No fim, você recebe"}</dt>
          <dd className={KPI_3}>{money(balance.net)}</dd>
        </div>
      </dl>
      {balance.both.length > 0 && (
        <ul aria-label="Dos dois lados" className="flex flex-col gap-1 text-sm">
          {balance.both.map((person) => (
            <li key={person.who} className="break-words">
              <strong className="font-semibold">{person.who}</strong> te deve{" "}
              {money(person.receive)} e você deve {money(person.pay)}:{" "}
              {person.net === "0.00"
                ? "estão quites."
                : isNegative(person.net)
                  ? `descontando, você paga ${money(person.net)}.`
                  : `descontando, você recebe ${money(person.net)}.`}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
