import type { FinanceCategory } from "@/lib/finance";

type Kind = FinanceCategory["kind"];

/**
 * As categorias de um `<select>`, separadas em gastos e receitas.
 *
 * `kind` deixa só um tipo. `amount` ordena pelo lançamento: na saída, só gastos; na entrada,
 * receitas primeiro e, depois, os gastos, porque um estorno volta para a categoria do gasto.
 * As que não contam como gasto nem renda (caixinha, investimentos) vêm à parte, no fim.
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
  const fits = (c: FinanceCategory) => only === undefined || only === c.kind || c.id === keep;
  // O resgate pode voltar para a categoria da aplicação, que é do tipo gasto.
  const outside = categories.filter(
    (c) => c.neutral && (fits(c) || (only === "income" && c.kind === "expense")),
  );
  const order: Kind[] = amount && !only ? ["income", "expense"] : ["expense", "income"];
  return (
    <>
      {order.map((of) => {
        const shown = categories.filter((c) => c.kind === of && !c.neutral && fits(c));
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
      {outside.length > 0 && (
        <optgroup label="Não contam como gasto nem renda">
          {outside.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </optgroup>
      )}
    </>
  );
}
