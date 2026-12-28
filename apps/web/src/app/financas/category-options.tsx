import type { FinanceCategory } from "@/lib/finance";

type Kind = FinanceCategory["kind"];

/**
 * As categorias de um `<select>`, separadas em gastos e receitas.
 *
 * `kind` deixa só um tipo. `amount` ordena pelo lançamento: na saída, só gastos; na entrada,
 * receitas primeiro e, depois, os gastos, porque um estorno volta para a categoria do gasto.
 * A já escolhida (`keep`) aparece sempre.
 */
export function CategoryOptions({
  categories,
  kind,
  amount,
  keep,
}: {
  categories: FinanceCategory[];
  kind?: Kind;
  amount?: string;
  keep?: string | null;
}) {
  const only = kind ?? (amount?.startsWith("-") ? "expense" : undefined);
  const order: Kind[] = amount && !only ? ["income", "expense"] : ["expense", "income"];
  return (
    <>
      {order.map((of) => {
        const shown = categories.filter(
          (c) => c.kind === of && (only === undefined || only === of || c.id === keep),
        );
        if (shown.length === 0) return null;
        const refund = of === "expense" && order[0] === "income";
        return (
          <optgroup
            key={of}
            label={of === "income" ? "Receitas" : refund ? "Estorno de um gasto" : "Gastos"}
          >
            {shown.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </optgroup>
        );
      })}
    </>
  );
}
