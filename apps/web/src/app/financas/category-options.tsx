import type { FinanceCategory } from "@/lib/finance";

/** As categorias de um `<select>`, separadas em gastos e receitas. */
export function CategoryOptions({ categories }: { categories: FinanceCategory[] }) {
  return (
    <>
      <optgroup label="Gastos">
        {categories
          .filter((c) => c.kind === "expense")
          .map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
      </optgroup>
      <optgroup label="Receitas">
        {categories
          .filter((c) => c.kind === "income")
          .map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
      </optgroup>
    </>
  );
}
