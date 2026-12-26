import { type Classed, type ClassKey, classKey, classNameOf } from "@/lib/class-key";

/** "all" no `onChange`: todas as classes. */
export const ALL_CLASSES = "all";

/** O filtro "Classe" da Análise e dos relatórios; some quando só há uma para escolher. */
export function ClassFilter({
  classes,
  value,
  onChange,
}: {
  classes: readonly Classed[];
  value: ClassKey | null;
  onChange: (next: ClassKey) => void;
}) {
  if (classes.length < 2 && value === null) return null;
  return (
    <label className="flex items-center gap-2 text-sm">
      <span className="text-muted">Classe</span>
      <select
        value={value ?? ALL_CLASSES}
        onChange={(event) => onChange(event.target.value)}
        className="border-line bg-bg focus-visible:outline-brand rounded-full border px-3 py-1.5 text-sm focus-visible:outline-2"
      >
        <option value={ALL_CLASSES}>Todas</option>
        {classes.map((c) => (
          <option key={classKey(c)} value={classKey(c)}>
            {classNameOf(c)}
          </option>
        ))}
      </select>
    </label>
  );
}
