"use client";

import { useState } from "react";

import { FIELD, LABEL } from "@/components/trade-form";
import {
  useConcentrationLimits,
  useSaveConcentrationLimits,
} from "@/components/use-concentration-limits";
import type { ClassSlice, Position } from "@/lib/api";
import { CLASS_LABEL } from "@/lib/classes";
import { concentration, parseLimit, type Limits } from "@/lib/concentration";
import { formatShare, type CurrencyCode } from "@/lib/format";

const FIELDS: { key: keyof Limits; label: string }[] = [
  { key: "asset", label: "Máximo em um ativo (%)" },
  { key: "class", label: "Máximo em uma classe (%)" },
];

/** O que passa do limite escolhido pela pessoa. Os limites ficam na conta (servidor). */
export function ConcentrationCard({
  positions,
  classes,
  currency,
  hidden,
}: {
  positions: Position[];
  classes: ClassSlice[];
  currency: CurrencyCode;
  hidden: boolean;
}) {
  const limits = useConcentrationLimits();
  const save = useSaveConcentrationLimits();
  const [edited, setEdited] = useState<Partial<Record<keyof Limits, string>>>({});
  const text = (key: keyof Limits) => edited[key] ?? limits[key]?.replace(".", ",") ?? "";
  const change = (key: keyof Limits, value: string) => {
    setEdited({ ...edited, [key]: value });
    if (value.trim() === "" || parseLimit(value) !== null) {
      save({ ...limits, [key]: parseLimit(value) });
    }
  };
  const result = concentration(positions, classes, currency, limits);
  const rows = [
    ...result.assets.map((a) => ({ ...a, name: a.key, limit: limits.asset })),
    ...result.classes.map((c) => ({ ...c, name: CLASS_LABEL[c.key], limit: limits.class })),
  ];

  return (
    <section
      id="concentracao"
      aria-labelledby="concentracao-titulo"
      className="bg-surface flex scroll-mt-24 flex-col gap-4 rounded-2xl p-5 sm:p-6"
    >
      <div>
        <h2 id="concentracao-titulo" className="font-display text-lg font-semibold">
          Concentração
        </h2>
        <p className="text-muted max-w-prose text-sm">
          Escolha quanto aceita em um só ativo e em uma só classe. O limite por ativo vale para o
          peso na bolsa (as posições desta moeda); em Posições você vê também o peso de cada ativo
          na carteira inteira, com a renda fixa. O peso de uma classe já soma a renda fixa e os
          fundos acompanhados pelo valor (a reserva fica fora). Os limites ficam guardados na sua
          conta e o plano de aporte avisa quando uma classe passaria do limite.
        </p>
      </div>
      <div className="grid gap-3 sm:max-w-md sm:grid-cols-2">
        {FIELDS.map((field) => {
          const invalid = text(field.key).trim() !== "" && parseLimit(text(field.key)) === null;
          return (
            <label key={field.key} className={LABEL}>
              {field.label}
              <input
                inputMode="decimal"
                value={text(field.key)}
                placeholder="sem limite"
                aria-invalid={invalid || undefined}
                onChange={(event) => change(field.key, event.target.value)}
                className={`${FIELD} w-full`}
              />
              {invalid && <span className="text-loss text-xs">Use um número de 1 a 100.</span>}
            </label>
          );
        })}
      </div>
      <div role="status">
        {limits.asset === null && limits.class === null ? (
          <p className="text-muted text-sm">Sem limite definido: nada é apontado.</p>
        ) : hidden ? (
          <p className="text-muted text-sm">Escondido junto com os valores.</p>
        ) : rows.length === 0 ? (
          <p className="text-gain text-sm font-semibold">✓ Nada acima dos seus limites.</p>
        ) : (
          <ul className="divide-line divide-y text-sm">
            {rows.map((row) => (
              <li key={row.key} className="flex flex-wrap justify-between gap-3 py-2">
                <span className="font-semibold">{row.name}</span>
                <span className="text-loss font-semibold tabular-nums">
                  ! {formatShare(row.weight)}{" "}
                  <span className="text-muted font-normal">
                    (limite {formatShare(row.limit ?? "0")})
                  </span>
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}
