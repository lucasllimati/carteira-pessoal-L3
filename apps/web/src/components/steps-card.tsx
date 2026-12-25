"use client";

import type { ReactNode } from "react";

export type Step = { id: string; title: string; hint: string; done: boolean };

const BOX = "bg-surface min-h-13 rounded-2xl px-5 sm:px-6";

/**
 * "Primeiros passos" em uma linha: quantos já foram e qual é o próximo. Abrir mostra a
 * lista. `steps` nulo (ainda carregando) guarda a mesma altura, e a tela não pula.
 */
export function StepsCard({
  steps,
  action,
  onDismiss,
}: {
  steps: Step[] | null;
  /** O que leva ao próximo passo. */
  action: ReactNode;
  onDismiss: () => void;
}) {
  if (steps === null) {
    return (
      <div role="status" className={`${BOX} animate-pulse`}>
        <span className="sr-only">Carregando os primeiros passos…</span>
      </div>
    );
  }
  const next = steps.find((step) => !step.done);
  if (!next) return null;
  const done = steps.filter((step) => step.done).length;
  return (
    <details className={BOX}>
      <summary className="flex min-h-13 cursor-pointer items-center text-sm">
        <span className="min-w-0 truncate">
          <span className="font-semibold">
            Primeiros passos · {done} de {steps.length}
          </span>
          <span className="text-muted"> · falta {lowerFirst(next.title)}</span>
        </span>
      </summary>
      <div className="flex flex-col gap-3 pb-4 text-sm">
        <ol className="flex flex-col gap-1">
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
        <div className="flex flex-wrap items-center gap-x-5 gap-y-1">
          {action}
          <button
            type="button"
            onClick={onDismiss}
            className="text-muted min-h-11 font-medium hover:underline sm:min-h-8"
          >
            Não mostrar mais
          </button>
        </div>
      </div>
    </details>
  );
}

function lowerFirst(text: string): string {
  return text.charAt(0).toLowerCase() + text.slice(1);
}
