import { FIELD_BASE } from "@/components/ui";
import type { IncomeKind } from "@/lib/api";
import { type IncomePicks, NO_PICKS, pickCount } from "@/lib/income-picks";

type Option = readonly [value: string, name: string];
const NAMES = {
  kinds: { label: "Tipo", all: "Todos os tipos" },
  classes: { label: "Classe", all: "Todas as classes" },
  tickers: { label: "Ativo", all: "Todos os ativos" },
} as const;

/** Uma linha de filtros para a tela toda; cada escolha vira uma etiqueta que sai no toque. */
export function IncomePicker({
  picks,
  options,
  onChange,
}: {
  picks: IncomePicks;
  options: Record<keyof IncomePicks, Option[]>;
  onChange: (picks: IncomePicks) => void;
}) {
  const fields = Object.keys(NAMES) as (keyof IncomePicks)[];
  const put = (field: keyof IncomePicks, values: string[]) =>
    onChange({ ...picks, [field]: values as IncomeKind[] });
  return (
    <div role="group" aria-label="Filtros da tela" className="flex flex-wrap items-center gap-2">
      {fields.map((field) => {
        const chosen: string[] = picks[field];
        const left = options[field].filter(([value]) => !chosen.includes(value));
        // Com uma opção só, filtrar não muda nada.
        if (options[field].length < 2) return null;
        return (
          <select
            key={field}
            aria-label={NAMES[field].label}
            value=""
            onChange={(event) => put(field, [...chosen, event.target.value])}
            className={`${FIELD_BASE} bg-surface max-w-full`}
          >
            <option value="">
              {chosen.length === 0 ? NAMES[field].all : `${NAMES[field].label}: mais um`}
            </option>
            {left.map(([value, name]) => (
              <option key={value} value={value}>
                {name}
              </option>
            ))}
          </select>
        );
      })}
      {fields.flatMap((field) =>
        (picks[field] as string[]).map((value) => {
          const name = options[field].find(([key]) => key === value)?.[1] ?? value;
          return (
            <button
              key={`${field}-${value}`}
              type="button"
              aria-label={`Tirar ${name} do filtro`}
              onClick={() =>
                put(
                  field,
                  (picks[field] as string[]).filter((item) => item !== value),
                )
              }
              className="bg-accent text-on-accent focus-visible:outline-brand min-h-9 rounded-full px-3 py-1.5 text-sm font-medium focus-visible:outline-2"
            >
              {name} <span aria-hidden="true">×</span>
            </button>
          );
        }),
      )}
      {pickCount(picks) > 1 && (
        <button
          type="button"
          onClick={() => onChange(NO_PICKS)}
          className="text-brand focus-visible:outline-brand min-h-9 text-sm font-medium underline underline-offset-2 focus-visible:outline-2"
        >
          Limpar filtros
        </button>
      )}
    </div>
  );
}
