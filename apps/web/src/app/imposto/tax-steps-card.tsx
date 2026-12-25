import Link from "next/link";

import { BTN_LINK, CARD, CARD_TITLE } from "@/components/ui";
import type { MonthlyTax } from "@/lib/api";
import { taxSteps } from "@/lib/tax-steps";

const STATE = {
  done: { mark: "✓", text: "feito", className: "bg-brand text-on-brand" },
  todo: { mark: "!", text: "a fazer", className: "bg-accent text-on-accent" },
  none: { mark: "–", text: "nada a fazer", className: "bg-mist text-muted" },
};

/** "Passo a passo do mês": os três passos do imposto da bolsa, com o que falta em cada um. */
export function TaxStepsCard({ data }: { data: MonthlyTax }) {
  return (
    <section aria-labelledby="passos-imposto" className={CARD}>
      <h2 id="passos-imposto" className={CARD_TITLE}>
        Passo a passo do mês
      </h2>
      <ol className="grid gap-4 text-sm lg:grid-cols-3">
        {taxSteps(data).map((step) => {
          const state = STATE[step.done === null ? "none" : step.done ? "done" : "todo"];
          return (
            <li key={step.title} className="flex gap-3">
              <span
                aria-hidden="true"
                className={`grid size-6 shrink-0 place-items-center rounded-full text-xs font-semibold ${state.className}`}
              >
                {state.mark}
              </span>
              <span className="flex flex-col">
                <span className="font-medium">
                  {step.title}
                  <span className="sr-only"> ({state.text})</span>
                </span>
                <span className="text-muted">{step.hint}</span>
                {step.href && step.done !== true && (
                  <Link href={step.href} className={BTN_LINK}>
                    {step.href === "/importar" ? "Importar" : "Resolver"}
                    <span className="sr-only">: {step.title}</span>
                  </Link>
                )}
              </span>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
