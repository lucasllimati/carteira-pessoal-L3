import { BridgeChart, type BridgeStep } from "@/components/charts/bridge-chart";
import { CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import { subtractMoney } from "@/lib/decimal";
import { barsTotal, type CategoryBar } from "@/lib/finance";
import { formatMoney, isNegative } from "@/lib/format";

const MAX = 7;

/** Do que entrou ao que sobrou: cada gasto tira um pedaço. As menores viram uma só. */
export function bridgeSteps(
  income: CategoryBar[],
  expense: CategoryBar[],
): Omit<BridgeStep, "text">[] {
  const cameIn = barsTotal(income);
  const net = subtractMoney(cameIn, barsTotal(expense));
  const spent = expense.filter((bar) => bar.total !== "0.00");
  const kept = spent.length > MAX ? spent.slice(0, MAX - 1) : spent;
  const rest = spent.slice(kept.length);
  const change = (label: string, total: string) => ({
    label,
    amount: subtractMoney("0.00", total),
    kind: "change" as const,
  });
  return [
    { label: "Entrou", amount: cameIn, kind: "total" },
    ...kept.map((bar) => change(bar.label, bar.total)),
    ...(rest.length > 0 ? [change(`Outras ${rest.length}`, barsTotal(rest))] : []),
    { label: isNegative(net) ? "Faltou" : "Sobrou", amount: net, kind: "total" },
  ];
}

export function MonthBridge({
  income,
  expense,
  hidden,
}: {
  income: CategoryBar[];
  expense: CategoryBar[];
  hidden: boolean;
}) {
  const empty = income.length + expense.length === 0;
  return (
    <section aria-labelledby="cascata" className={CARD}>
      <div>
        <h2 id="cascata" className={CARD_TITLE}>
          Do que entrou ao que sobrou
        </h2>
        <p className={SUBTITLE}>
          {empty
            ? "Nada entrou nem saiu neste mês."
            : "Cada gasto tira um pedaço do que entrou. O que você guardou não é gasto: está no que sobrou."}
        </p>
      </div>
      {!empty &&
        (hidden ? (
          <p className="text-muted py-6 text-center text-sm">
            Gráfico escondido junto com os valores.
          </p>
        ) : (
          <BridgeChart
            ariaLabel="Do que entrou ao que sobrou, em reais"
            steps={bridgeSteps(income, expense).map((step) => ({
              ...step,
              text: formatMoney(step.amount, "BRL"),
            }))}
          />
        ))}
    </section>
  );
}
