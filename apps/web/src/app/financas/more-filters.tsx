"use client";

import { MoneyInput } from "@/components/number-input";
import { FIELD_BASE, ROW_LINK } from "@/components/ui";
import type * as api from "@/lib/api";
import { WAY_LABELS } from "@/lib/payment-ways";
import { countMore, type Filters, NO_MORE } from "@/lib/transaction-filters";

const PICK = `${FIELD_BASE} min-w-0 max-sm:flex-1 max-sm:basis-36 sm:max-w-52`;

const WAYS = Object.keys(WAY_LABELS) as api.PaymentWay[];

/** Pessoa, ligação, forma de pagamento, faixa de valor, parcelados, parte de terceiros e lembrete. */
export function MoreFilters({
  filters,
  people,
  onChange,
}: {
  filters: Filters;
  people: string[];
  onChange: (patch: Partial<Filters>) => void;
}) {
  const used = countMore(filters);
  return (
    <details className="text-sm" open={used > 0 || undefined}>
      <summary className="text-brand focus-visible:outline-brand min-h-11 w-fit cursor-pointer py-2 font-medium focus-visible:outline-2 sm:min-h-0">
        Mais filtros{used > 0 && ` (${used})`}
      </summary>
      <div className="flex flex-wrap items-center gap-2 pt-2">
        <select
          aria-label="Pessoa"
          value={filters.person ?? ""}
          onChange={(e) => onChange({ person: e.target.value || undefined })}
          className={PICK}
        >
          <option value="">Qualquer pessoa</option>
          {[...new Set([...people, ...(filters.person ? [filters.person] : [])])].map((name) => (
            <option key={name} value={name}>
              {name}
            </option>
          ))}
        </select>
        <select
          aria-label="Vínculo"
          value={filters.link ?? ""}
          onChange={(e) =>
            onChange({ link: (e.target.value || undefined) as Filters["link"] | undefined })
          }
          className={PICK}
        >
          <option value="">Com e sem vínculo</option>
          <option value="with">Só com vínculo</option>
          <option value="without">Só sem vínculo</option>
        </select>
        <select
          aria-label="Forma de pagamento"
          value={filters.paid ?? ""}
          onChange={(e) => onChange({ paid: WAYS.find((way) => way === e.target.value) })}
          className={PICK}
        >
          <option value="">Qualquer forma de pagamento</option>
          {WAYS.map((way) => (
            <option key={way} value={way}>
              {WAY_LABELS[way]}
            </option>
          ))}
        </select>
        {(["min", "max"] as const).map((key) => (
          <MoneyInput
            key={key}
            aria-label={key === "min" ? "Valor a partir de" : "Valor até"}
            placeholder={key === "min" ? "De R$" : "Até R$"}
            value={filters[key] ?? ""}
            maxLength={15}
            onChange={(e) => onChange({ [key]: e.target.value || undefined })}
            className={`${FIELD_BASE} w-28`}
          />
        ))}
        {(
          [
            ["installments", "Só parcelados"],
            ["others", "Só com parte de terceiros"],
            ["reminder", "Só com lembrete"],
          ] as const
        ).map(([key, label]) => (
          <label key={key} className="flex min-h-11 items-center gap-2 px-1">
            <input
              type="checkbox"
              checked={filters[key] === true}
              onChange={(e) => onChange({ [key]: e.target.checked || undefined })}
              className="accent-brand size-4"
            />
            {label}
          </label>
        ))}
        {used > 0 && (
          <button type="button" onClick={() => onChange(NO_MORE)} className={ROW_LINK}>
            Limpar estes
          </button>
        )}
      </div>
    </details>
  );
}
