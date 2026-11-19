export const th = "px-4 py-3 font-medium whitespace-nowrap";
export const td = "px-4 py-3.5 text-right tabular-nums whitespace-nowrap";

/** Selo de preço médio incompleto (bonificação ou subscrição sem custo informado). */
export function CostPending() {
  return (
    <span
      title="Bonificação ou subscrição sem custo informado: o preço médio está incompleto."
      className="bg-warn-bg text-warn-ink rounded-full px-2 py-0.5 text-xs font-semibold whitespace-nowrap"
    >
      custo a informar
    </span>
  );
}
