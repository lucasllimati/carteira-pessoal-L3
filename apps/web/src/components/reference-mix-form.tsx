"use client";

import { useState } from "react";

import { type Mix, MIX_KEY, MIX_NAMES, type MixKey, mixTotal, readMix } from "@/lib/reference-mix";

import { BTN_LINK, BTN_SECONDARY, FIELD } from "./ui";

/** A mistura guardada neste navegador (`null` sem nenhuma ou com o armazenamento bloqueado). */
export function storedMix(): Mix | null {
  try {
    return readMix(window.localStorage.getItem(MIX_KEY));
  } catch {
    return null;
  }
}

function store(mix: Mix | null) {
  try {
    if (mix) window.localStorage.setItem(MIX_KEY, JSON.stringify(mix));
    else window.localStorage.removeItem(MIX_KEY);
  } catch {
    // armazenamento bloqueado: a mistura vale só enquanto a tela está aberta
  }
}

/** "Comparar com a minha mistura": os pesos de cada índice, somando 100%. */
export function ReferenceMixForm({
  mix,
  available,
  onChange,
}: {
  mix: Mix | null;
  /** Os índices com dado no período. */
  available: MixKey[];
  onChange: (mix: Mix | null) => void;
}) {
  const [weights, setWeights] = useState<Partial<Record<MixKey, string>>>(() =>
    Object.fromEntries(Object.entries(mix ?? {}).map(([key, value]) => [key, String(value)])),
  );
  const options = MIX_NAMES.filter(([key]) => available.includes(key));
  const typed: Mix = Object.fromEntries(options.map(([key]) => [key, Number(weights[key] || "0")]));
  const total = mixTotal(typed);

  function save(next: Mix | null) {
    store(next);
    onChange(next);
    if (!next) setWeights({});
  }

  return (
    <details className="text-sm">
      <summary className="text-brand focus-visible:outline-brand flex min-h-11 cursor-pointer items-center font-medium focus-visible:outline-2 sm:min-h-8">
        Comparar com uma mistura minha
      </summary>
      <form
        className="flex flex-col gap-3 pt-2"
        onSubmit={(event) => {
          event.preventDefault();
          const next = readMix(JSON.stringify(typed));
          if (next) save(next);
        }}
      >
        <p className="text-muted max-w-prose">
          Dê um peso a cada índice, somando 100%. Os pesos valem no começo do período e não são
          rebalanceados. Fundos imobiliários ainda não têm índice aqui.
        </p>
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
          {options.map(([key, name]) => (
            <label key={key} className="flex flex-col gap-1 font-medium">
              {name} (%)
              <input
                inputMode="numeric"
                maxLength={3}
                value={weights[key] ?? ""}
                placeholder="0"
                onChange={(event) =>
                  setWeights({ ...weights, [key]: event.target.value.replace(/\D/g, "") })
                }
                className={FIELD}
              />
            </label>
          ))}
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <button type="submit" disabled={total !== 100} className={BTN_SECONDARY}>
            Comparar
          </button>
          {mix && (
            <button type="button" onClick={() => save(null)} className={BTN_LINK}>
              Tirar a mistura
            </button>
          )}
          <span role="status" className="text-muted">
            Soma: {total}%{total !== 100 && " (precisa dar 100%)"}
          </span>
        </div>
      </form>
    </details>
  );
}
