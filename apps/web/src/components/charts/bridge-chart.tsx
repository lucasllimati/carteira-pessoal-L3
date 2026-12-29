import { toChartNumber } from "@/lib/format";

/** `total` parte do zero (início e fim); `change` começa onde a barra anterior parou. */
export type BridgeStep = { label: string; amount: string; text: string; kind: "total" | "change" };

/**
 * Ponte ("waterfall") em barras deitadas: do começo ao fim, com o que somou e o que tirou. Os
 * valores estão escritos ao lado, então o desenho fica fora do leitor de tela.
 */
export function BridgeChart({ steps, ariaLabel }: { steps: BridgeStep[]; ariaLabel: string }) {
  const spans = bridgeSpans(steps);
  const ends = spans.flatMap(({ from, to }) => [from, to]);
  const low = Math.min(0, ...ends);
  const range = Math.max(0, ...ends) - low || 1;
  return (
    <ul aria-label={ariaLabel} className="flex flex-col gap-3 text-sm">
      {steps.map((step, index) => {
        const { from, to } = spans[index];
        const color =
          step.kind === "total" ? "bg-series-1" : to < from ? "bg-loss" : "bg-[var(--cat-1)]";
        return (
          <li key={step.label} className="flex flex-col gap-1">
            <span className="flex justify-between gap-3">
              <span>{step.label}</span>
              <span className="shrink-0 font-semibold tabular-nums">{step.text}</span>
            </span>
            <span aria-hidden="true" className="bg-mist relative block h-3 rounded-full">
              <span
                className={`absolute inset-y-0 min-w-0.5 rounded-full forced-color-adjust-none ${color}`}
                style={{
                  left: `${((Math.min(from, to) - low) / range) * 100}%`,
                  width: `${(Math.abs(to - from) / range) * 100}%`,
                }}
              />
            </span>
          </li>
        );
      })}
    </ul>
  );
}

/** Onde cada barra começa e termina, na escala do dinheiro. */
export function bridgeSpans(steps: readonly BridgeStep[]): { from: number; to: number }[] {
  let at = 0;
  return steps.map(({ kind, amount }) => {
    const value = toChartNumber(amount);
    const from = kind === "total" ? 0 : at;
    at = from + value;
    return { from, to: at };
  });
}
