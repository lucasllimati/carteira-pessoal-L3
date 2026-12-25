"use client";

import { MoneyInput, PercentInput } from "@/components/number-input";
import {
  type FieldErrors,
  type OneOffField,
  type SimulatorFields,
  TAX_OPTIONS,
} from "@/lib/simulator-form";
import type { TaxRule } from "@/lib/scenario";

import { SimulatorField } from "./simulator-field";
import { BTN_LINK, FIELD, LABEL, ROW_QUIET } from "./ui";

const MAX_ONE_OFFS = 10;

/** As opções que nem todo mundo usa: inflação, imposto, retirada e valores avulsos. */
export function SimulatorOptions({
  fields,
  errors,
  onChange,
}: {
  fields: SimulatorFields;
  errors: FieldErrors;
  onChange: (part: Partial<SimulatorFields>) => void;
}) {
  const edit = (id: number, part: Partial<OneOffField>) =>
    onChange({
      oneOffs: fields.oneOffs.map((item) => (item.id === id ? { ...item, ...part } : item)),
    });
  const add = () =>
    onChange({
      oneOffs: [
        ...fields.oneOffs,
        {
          id: Math.max(0, ...fields.oneOffs.map((item) => item.id)) + 1,
          kind: "in",
          year: "1",
          amount: "",
        },
      ],
    });
  const percent = (key: "inflation" | "raise" | "fee" | "volatility", label: string) => (
    <SimulatorField label={label} error={errors[key]}>
      {(a11y) => (
        <PercentInput
          {...a11y}
          value={fields[key]}
          placeholder="0"
          onChange={(e) => onChange({ [key]: e.target.value })}
          className={FIELD}
        />
      )}
    </SimulatorField>
  );

  return (
    <details className="border-line rounded-xl border px-4 py-1">
      <summary className="text-brand focus-visible:outline-brand flex min-h-11 cursor-pointer items-center text-sm font-medium focus-visible:outline-2">
        Inflação, imposto, retiradas e valores avulsos
      </summary>
      <div className="flex flex-col gap-5 pt-1 pb-4">
        <div className="grid items-start gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {percent("inflation", "Inflação ao ano (%)")}
          {percent("raise", "Reajuste do aporte ao ano (%)")}
          {percent("fee", "Taxa de administração ao ano (%)")}
          {percent("volatility", "Oscilação ao ano (%)")}
          <label className={`${LABEL} sm:col-span-2`}>
            Imposto no resgate
            <select
              value={fields.tax}
              onChange={(e) => onChange({ tax: e.target.value as TaxRule })}
              className={FIELD}
            >
              {TAX_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </label>
          <SimulatorField label="Retirar por mês (R$ de hoje)" error={errors.withdraw}>
            {(a11y) => (
              <MoneyInput
                {...a11y}
                value={fields.withdraw}
                placeholder="não retirar"
                onChange={(e) => onChange({ withdraw: e.target.value })}
                className={FIELD}
              />
            )}
          </SimulatorField>
          <SimulatorField label="A partir do ano" error={errors.withdrawYear}>
            {(a11y) => (
              <input
                {...a11y}
                inputMode="numeric"
                maxLength={2}
                value={fields.withdrawYear}
                placeholder="10"
                onChange={(e) => onChange({ withdrawYear: e.target.value })}
                className={FIELD}
              />
            )}
          </SimulatorField>
        </div>
        {fields.withdraw.trim() !== "" && (
          <label className="flex min-h-11 items-center gap-2 text-sm sm:min-h-8">
            <input
              type="checkbox"
              checked={fields.keepInvesting}
              onChange={(e) => onChange({ keepInvesting: e.target.checked })}
              className="accent-brand size-4"
            />
            Continuar aportando depois que a retirada começar
          </label>
        )}
        <div className="flex flex-col gap-3">
          <p className="text-sm font-medium">Entradas e saídas avulsas</p>
          {fields.oneOffs.map((item, index) => (
            <div
              key={item.id}
              role="group"
              aria-label={`Valor avulso ${index + 1}`}
              className="grid grid-cols-2 items-end gap-3 sm:grid-cols-[1fr_7rem_1fr_auto]"
            >
              <label className={LABEL}>
                Tipo
                <select
                  value={item.kind}
                  onChange={(e) => edit(item.id, { kind: e.target.value as "in" | "out" })}
                  className={FIELD}
                >
                  <option value="in">Entrada (13º, venda)</option>
                  <option value="out">Saída (carro, viagem)</option>
                </select>
              </label>
              <SimulatorField label="No fim do ano" error={errors[`year-${item.id}`]}>
                {(a11y) => (
                  <input
                    {...a11y}
                    inputMode="numeric"
                    maxLength={2}
                    value={item.year}
                    onChange={(e) => edit(item.id, { year: e.target.value })}
                    className={FIELD}
                  />
                )}
              </SimulatorField>
              <SimulatorField label="Valor (R$)" error={errors[`amount-${item.id}`]}>
                {(a11y) => (
                  <MoneyInput
                    {...a11y}
                    value={item.amount}
                    placeholder="10.000,00"
                    onChange={(e) => edit(item.id, { amount: e.target.value })}
                    className={FIELD}
                  />
                )}
              </SimulatorField>
              <button
                type="button"
                aria-label={`Remover valor avulso ${index + 1}`}
                onClick={() =>
                  onChange({ oneOffs: fields.oneOffs.filter((other) => other.id !== item.id) })
                }
                className={ROW_QUIET}
              >
                Remover
              </button>
            </div>
          ))}
          {fields.oneOffs.length < MAX_ONE_OFFS && (
            <button type="button" onClick={add} className={`${BTN_LINK} self-start`}>
              Adicionar valor avulso
            </button>
          )}
        </div>
      </div>
    </details>
  );
}
