"use client";

import { useCallback, useState } from "react";

import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { firstSteps } from "@/lib/finance";

import type { TabName } from "./finance-view";

const DISMISSED = "carteira:finance-first-steps";

function wasDismissed(): boolean {
  try {
    return localStorage.getItem(DISMISSED) === "off";
  } catch {
    return false;
  }
}

/**
 * Primeiros passos: o que já foi feito e o próximo, com um toque para ir à aba. Some
 * quando tudo estiver feito ou quando a pessoa pedir (preferência só deste navegador). Se
 * a leitura de orçamento ou previsão falhar, o cartão não aparece.
 */
export function FirstSteps({
  month,
  entries,
  categorized,
  onOpen,
}: {
  month: string;
  entries: number;
  categorized: boolean;
  onOpen: (tab: TabName) => void;
}) {
  const [hidden, setHidden] = useState(wasDismissed);
  const load = useCallback(async () => {
    const [budget, forecasts, rules] = await Promise.all([
      api.getMonthBudget(month),
      api.listForecasts(),
      api.listFinanceRules(),
    ]);
    return {
      budgets: budget.lines.some((line) => line.budget !== null),
      forecasts: forecasts.length > 0,
      rules: rules.length > 0,
    };
  }, [month]);
  const extra = useResource(load);
  if (hidden || extra.state.kind !== "ready") return null;
  const { rules, ...found } = extra.state.data;
  // Uma regra criada vale como "já categorizou", mesmo num mês ainda sem lançamentos.
  const steps = firstSteps({ entries, categorized: categorized || rules, ...found });
  const next = steps.find((step) => !step.done);
  if (!next) return null;
  const done = steps.filter((step) => step.done).length;
  return (
    <section
      aria-labelledby="primeiros-passos"
      className="bg-surface flex flex-col gap-4 rounded-2xl p-5 sm:p-6"
    >
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="primeiros-passos" className="font-display text-lg font-semibold">
          Primeiros passos · {done} de {steps.length}
        </h2>
        <button
          type="button"
          onClick={() => {
            try {
              localStorage.setItem(DISMISSED, "off");
            } catch {
              // navegação privada: some só nesta visita
            }
            setHidden(true);
          }}
          className="text-muted text-sm font-medium hover:underline"
        >
          Não mostrar mais
        </button>
      </div>
      <ol className="flex flex-col gap-1 text-sm">
        {steps.map((step) => (
          <li key={step.id} className="flex gap-2">
            <span aria-hidden="true">{step.done ? "✓" : "○"}</span>
            <span className={step.done ? "text-muted" : ""}>
              <span className="font-medium">{step.title}</span>
              <span className="sr-only">{step.done ? " (feito)" : " (falta)"}</span>
              {step === next && <span className="text-muted"> · {step.hint}</span>}
            </span>
          </li>
        ))}
      </ol>
      <button
        type="button"
        onClick={() => onOpen(next.tab)}
        className="text-brand self-start text-sm font-semibold hover:underline"
      >
        Ir para: {next.title}
      </button>
    </section>
  );
}

const TERMS: [string, string][] = [
  ["OFX", "Arquivo de extrato que o banco exporta (Money/Quicken). CSV e Excel também servem."],
  ["Categoria", "Em que o dinheiro foi gasto ou de onde veio."],
  ["Regra", "“Descrição contém X” põe o lançamento numa categoria sozinho."],
  [
    "Transferência",
    "Dinheiro entre duas contas suas, como pagar a fatura do cartão: não é gasto nem receita.",
  ],
  ["Fatura", "As compras do cartão até o fechamento, pagas no vencimento."],
  ["Orçamento", "Quanto você quer gastar por mês numa categoria."],
  ["Previsão", "Um gasto que ainda vem: todo mês, de tempos em tempos ou uma vez."],
  [
    "Para terceiros",
    "O que você pagou por outra pessoa e vai receber de volta. Não conta como gasto seu.",
  ],
];

export function Glossary() {
  return (
    <details className="text-sm">
      <summary className="text-brand cursor-pointer font-medium">
        O que significam esses termos?
      </summary>
      <dl className="bg-surface mt-2 grid gap-2 rounded-2xl p-4 sm:grid-cols-2">
        {TERMS.map(([term, meaning]) => (
          <div key={term}>
            <dt className="font-semibold">{term}</dt>
            <dd className="text-muted">{meaning}</dd>
          </div>
        ))}
      </dl>
    </details>
  );
}
