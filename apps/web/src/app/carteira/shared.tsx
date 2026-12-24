export const th = "px-4 py-3 font-medium whitespace-nowrap";
export const td = "px-4 py-3.5 text-right tabular-nums whitespace-nowrap";

/** Selo de custo incompleto (evento sem custo informado ou venda maior que a posição). */
export function CostPending() {
  return (
    <span
      title="Falta o custo de uma bonificação ou subscrição, ou a compra de uma venda maior que a posição."
      className="bg-warn-bg text-warn-ink rounded-full px-2 py-0.5 text-xs font-semibold whitespace-nowrap"
    >
      custo a informar
    </span>
  );
}

/** Sem o dado. */
export const Dash = () => <span className="text-muted">—</span>;
