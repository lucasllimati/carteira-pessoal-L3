import type * as api from "@/lib/api";
import { formatMoney } from "@/lib/format";

/** O valor com o sinal, também para o leitor de tela. */
export function SignedMoney({
  item,
  hidden,
}: {
  item: Pick<api.FinanceTransaction, "amount" | "currency">;
  hidden: boolean;
}) {
  const out = item.amount.startsWith("-");
  return (
    <>
      {!hidden && <span aria-hidden="true">{out ? "− " : "+ "}</span>}
      {formatMoney(item.amount.replace("-", ""), item.currency, hidden)}
      <span className="sr-only">{out ? " (saída)" : " (entrada)"}</span>
    </>
  );
}
