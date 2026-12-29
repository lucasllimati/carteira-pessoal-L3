"use client";

import { useId, useState } from "react";

import { usePortfolio } from "@/components/portfolio-provider";
import { addCompared, MAX_COMPARED } from "@/lib/returns";

import { BTN_SECONDARY, FIELD, LABEL } from "./ui";

const CHIP =
  "focus-visible:outline-brand rounded-full border px-3 py-1 text-sm focus-visible:outline-2";

/**
 * Escolha dos ativos que entram na Rentabilidade ao lado da carteira: qualquer código com
 * preço (B3, exterior, cripto), com os da carteira como sugestão e um atalho para o bitcoin.
 */
export function CompareAssets({
  codes,
  onChange,
}: {
  codes: string[];
  onChange: (codes: string[]) => void;
}) {
  const { data } = usePortfolio();
  const [typed, setTyped] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const id = useId();
  const add = (code: string) => {
    const next = addCompared(codes, code);
    if ("problem" in next) {
      setProblem(next.problem);
      return;
    }
    setProblem(null);
    setTyped("");
    onChange(next.codes);
  };
  return (
    <form
      aria-label="Comparar com um ativo"
      className="flex flex-col gap-2"
      onSubmit={(event) => {
        event.preventDefault();
        add(typed);
      }}
    >
      <div className="flex flex-wrap items-end gap-2">
        <label className={`${LABEL} w-44`}>
          Comparar com um ativo
          <input
            value={typed}
            onChange={(event) => setTyped(event.target.value)}
            list={`${id}-codigos`}
            maxLength={12}
            placeholder="PETR4, AAPL, BTC"
            autoComplete="off"
            aria-invalid={problem !== null}
            aria-describedby={problem ? `${id}-erro` : undefined}
            className={FIELD}
          />
        </label>
        <datalist id={`${id}-codigos`}>
          {[...new Set((data?.positions ?? []).map((p) => p.ticker))].sort().map((code) => (
            <option key={code} value={code} />
          ))}
        </datalist>
        <button type="submit" className={BTN_SECONDARY}>
          Acrescentar
        </button>
        {!codes.includes("BTC") && codes.length < MAX_COMPARED && (
          <button type="button" onClick={() => add("BTC")} className={BTN_SECONDARY}>
            Bitcoin
          </button>
        )}
        {codes.map((code) => (
          <button
            key={code}
            type="button"
            aria-label={`Tirar ${code} do gráfico`}
            onClick={() => {
              setProblem(null);
              onChange(codes.filter((c) => c !== code));
            }}
            className={`${CHIP} bg-accent text-on-accent border-transparent font-semibold`}
          >
            {code} <span aria-hidden="true">×</span>
          </button>
        ))}
      </div>
      {problem && (
        <p id={`${id}-erro`} role="alert" className="text-loss text-sm">
          {problem}
        </p>
      )}
    </form>
  );
}
