import { monthBalance } from "@/lib/budget-month";
import { formatMoney, formatShare } from "@/lib/format";

/**
 * O mês no topo do Orçamento em três números: quanto entrou, quanto saiu e o que sobrou ou
 * faltou (com a parte da receita que isso é). Em reais; a palavra diz o lado, não só a cor.
 */
export function MonthCards({
  income,
  spent,
  hidden,
  current,
}: {
  income: string;
  spent: string;
  hidden: boolean;
  /** O mês escolhido é o de hoje: o mês ainda não fechou. */
  current: boolean;
}) {
  const balance = monthBalance(income, spent);
  const when = current ? "até hoje" : "no mês";
  return (
    <dl className="grid gap-3 sm:grid-cols-3">
      <Card label="Receita do mês">{formatMoney(income, "BRL", hidden)}</Card>
      <Card label="Gasto do mês">{formatMoney(spent, "BRL", hidden)}</Card>
      <Card
        label={`${balance.kind === "short" ? "Faltou" : "Sobrou"} ${when}`}
        hint={
          hidden
            ? undefined
            : balance.share === null
              ? "Sem receita neste mês ainda"
              : `${formatShare(balance.share)} da receita`
        }
        tone={balance.kind === "short" && !hidden ? "loss" : undefined}
      >
        {formatMoney(balance.amount, "BRL", hidden)}
      </Card>
    </dl>
  );
}

function Card({
  label,
  hint,
  tone,
  children,
}: {
  label: string;
  hint?: string;
  tone?: "loss";
  children: React.ReactNode;
}) {
  return (
    <div className="bg-surface rounded-2xl p-4">
      <dt className="text-muted text-sm">{label}</dt>
      <dd className={`text-xl font-semibold tabular-nums ${tone === "loss" ? "text-loss" : ""}`}>
        {children}
      </dd>
      {hint && <dd className="text-muted text-xs tabular-nums">{hint}</dd>}
    </div>
  );
}
