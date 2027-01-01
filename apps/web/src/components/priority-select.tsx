import { PRIORITIES } from "@/lib/watch-priority";

/** A escolha da nota de 1 a 5 (quanto quer comprar); vazio = sem nota. */
export function PrioritySelect({
  value,
  onChange,
  className,
  disabled,
  label,
}: {
  value: number | null;
  onChange: (value: number | null) => void;
  className: string;
  disabled?: boolean;
  /** Nome para o leitor de tela quando não há um `label` em volta. */
  label?: string;
}) {
  return (
    <select
      value={value ?? ""}
      disabled={disabled}
      aria-label={label}
      onChange={(event) => onChange(event.target.value === "" ? null : Number(event.target.value))}
      className={className}
    >
      <option value="">Sem nota</option>
      {PRIORITIES.map((p) => (
        <option key={p.value} value={p.value}>
          {p.label}
        </option>
      ))}
    </select>
  );
}
