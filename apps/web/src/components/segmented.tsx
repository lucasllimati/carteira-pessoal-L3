"use client";

/**
 * Seletor de poucas opções, uma de cada vez (o trilho arredondado). `count` aparece ao lado do
 * nome quando há algo a ver. Com muitas opções ou nomes longos, quebra linha em vez de rolar.
 */
export function Segmented<T extends string>({
  label,
  options,
  value,
  onChange,
}: {
  label: string;
  options: readonly { value: T; label: string; count?: number }[];
  value: T;
  onChange: (value: T) => void;
}) {
  return (
    <div
      role="group"
      aria-label={label}
      className="bg-mist flex w-fit max-w-full flex-wrap rounded-2xl p-1 text-sm font-medium"
    >
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          aria-pressed={option.value === value}
          onClick={() => onChange(option.value)}
          className={`focus-visible:outline-brand min-h-9 rounded-xl px-2 py-1.5 whitespace-nowrap focus-visible:outline-2 sm:px-2.5 ${
            option.value === value ? "bg-surface text-ink shadow-sm" : "text-muted hover:text-ink"
          }`}
        >
          {option.label}
          {option.count ? (
            <span className="bg-accent text-on-accent ml-1 inline-block min-w-5 rounded-full px-1.5 text-center text-xs font-semibold tabular-nums">
              {option.count}
            </span>
          ) : null}
        </button>
      ))}
    </div>
  );
}
