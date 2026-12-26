"use client";

import { useState } from "react";

import { PercentInput } from "@/components/number-input";
import { RiskProfilePicker } from "@/components/risk-profile-picker";
import { FIELD, LABEL } from "@/components/trade-form";
import {
  useConcentrationLimits,
  useSaveConcentrationLimits,
} from "@/components/use-concentration-limits";
import type { ClassSlice, Position } from "@/lib/api";
import { concentration, parseLimit, type Limits } from "@/lib/concentration";
import { formatShare, type CurrencyCode } from "@/lib/format";
import { matchingProfile, targetsAboveLimit } from "@/lib/risk-profile";
import { CARD } from "@/components/ui";

const FIELDS: { key: keyof Limits; label: string }[] = [
  { key: "asset", label: "Máximo em um ativo (%)" },
  { key: "class", label: "Máximo em uma classe (%)" },
];

/** O que passa do limite escolhido pela pessoa. Os limites ficam na conta (servidor). */
export function ConcentrationCard({
  positions,
  classes,
  targetClasses = classes,
  currency,
  hidden,
}: {
  positions: Position[];
  classes: ClassSlice[];
  /** Em "Tudo", as classes com as metas de cada moeda (as somadas em reais não têm meta). */
  targetClasses?: ClassSlice[];
  currency: CurrencyCode;
  hidden: boolean;
}) {
  const limits = useConcentrationLimits();
  const save = useSaveConcentrationLimits();
  const [edited, setEdited] = useState<Partial<Record<keyof Limits, string>>>({});
  // Limites de antes de escolher um perfil, para desfazer; somem ao digitar um limite.
  const [previous, setPrevious] = useState<Limits | null>(null);
  const apply = (next: Limits, undo: Limits | null) => {
    setEdited({});
    setPrevious(undo);
    save(next);
  };
  const text = (key: keyof Limits) => edited[key] ?? limits[key]?.replace(".", ",") ?? "";
  const change = (key: keyof Limits, value: string) => {
    setEdited({ ...edited, [key]: value });
    setPrevious(null);
    if (value.trim() === "" || parseLimit(value) !== null) {
      save({ ...limits, [key]: parseLimit(value) });
    }
  };
  const result = concentration(positions, classes, currency, limits);
  const targets = (targetClasses === classes ? [currency] : (["BRL", "USD"] as const)).flatMap(
    (each) => targetsAboveLimit(targetClasses, each, limits.class),
  );
  const rows = [
    ...result.assets.map((a) => ({ ...a, name: a.key, limit: limits.asset })),
    ...result.classes.map((c) => ({ ...c, limit: limits.class })),
  ];

  return (
    <section
      id="concentracao"
      aria-labelledby="concentracao-titulo"
      className={`${CARD} scroll-mt-24`}
    >
      <div>
        <h2 id="concentracao-titulo" className="font-display text-lg font-semibold">
          Concentração
        </h2>
        <p className="text-muted max-w-prose text-sm">
          Escolha quanto aceita em um só ativo e em uma só classe. Os dois pesos são sobre a que o
          filtro de moeda mostra: bolsa, renda fixa e fundos, sem a reserva de emergência. Os
          limites ficam guardados na sua conta e o plano de aporte avisa quando uma classe passaria
          do limite.
        </p>
      </div>
      <RiskProfilePicker
        limits={limits}
        previous={previous}
        onChoose={(next) => {
          // Clicar no perfil já em uso não muda nada nem apaga o "desfazer".
          if (matchingProfile(limits) !== matchingProfile(next)) apply(next, previous ?? limits);
        }}
        onUndo={() => previous && apply(previous, null)}
      />
      <div className="grid gap-3 sm:max-w-md sm:grid-cols-2">
        {FIELDS.map((field) => {
          const invalid = text(field.key).trim() !== "" && parseLimit(text(field.key)) === null;
          return (
            <label key={field.key} className={LABEL}>
              {field.label}
              <PercentInput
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
        {!hidden &&
          targets.map((row) => (
            <p key={row.key} className="text-warn-ink mt-2 text-sm">
              ! Sua meta para {row.name} ({formatShare(row.target)}) é maior que o limite por classe
              ({formatShare(limits.class ?? "0")}). Ajuste um dos dois.
            </p>
          ))}
      </div>
    </section>
  );
}
