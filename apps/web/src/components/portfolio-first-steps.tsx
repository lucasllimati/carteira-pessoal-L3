"use client";

import Link from "next/link";
import { useCallback, useState } from "react";

import { usePortfolio } from "@/components/portfolio-provider";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { portfolioFirstSteps } from "@/lib/portfolio-steps";

const DISMISSED = "carteira:portfolio-first-steps";
const CHECKED = "carteira:portfolio-checked";

/** Resumo curto do e-mail (não criptográfico): a chave separa pessoas sem guardar o e-mail. */
function ownerTag(email: string): string {
  let hash = 5381;
  for (const char of email.toLowerCase()) hash = ((hash * 33) ^ char.charCodeAt(0)) >>> 0;
  return hash.toString(36);
}

function read(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

function write(key: string, value: string) {
  try {
    localStorage.setItem(key, value);
  } catch {
    // navegação privada: vale só nesta visita
  }
}

/**
 * Primeiros passos da carteira na Visão geral: trazer da B3, conferir, definir uma meta e
 * ligar as cotações, com o próximo destacado. Some quando tudo estiver feito ou quando a
 * pessoa pedir (preferência deste navegador). Conferir é a pessoa quem marca. Meta conta a
 * de patrimônio ou renda e a meta de alocação de alguma classe.
 */
export function PortfolioFirstSteps({ classTargets }: { classTargets: boolean }) {
  const { quotes, setQuotes, status, session, activePortfolioId } = usePortfolio();
  // Por pessoa e por carteira: no mesmo navegador, outra pessoa não herda "já conferi".
  const owner = session.kind === "signed-in" ? ownerTag(session.account.email) : "anon";
  const scope = `${owner}:${activePortfolioId ?? "main"}`;
  const dismissedKey = `${DISMISSED}:${scope}`;
  const checkedKey = `${CHECKED}:${scope}`;
  const [dismissed, setDismissed] = useState(() => read(dismissedKey) === "off");
  const [checked, setChecked] = useState(() => read(checkedKey) === "yes");
  // Dispensado, nem busca as metas.
  const loadGoals = useCallback(
    () => (dismissed ? Promise.resolve([]) : api.listGoals()),
    [dismissed],
  );
  const goals = useResource(loadGoals);
  if (dismissed || goals.state.kind !== "ready") return null;
  const steps = portfolioFirstSteps({
    checked,
    goals: classTargets || goals.state.data.length > 0,
    quotes,
  });
  const next = steps.find((step) => !step.done);
  if (!next) return null;
  const done = steps.filter((step) => step.done).length;
  return (
    <section
      aria-labelledby="primeiros-passos-carteira"
      className="bg-surface flex flex-col gap-4 rounded-2xl p-5 sm:p-6"
    >
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="primeiros-passos-carteira" className="font-display text-lg font-semibold">
          Primeiros passos · {done} de {steps.length}
        </h2>
        <button
          type="button"
          onClick={() => {
            write(dismissedKey, "off");
            setDismissed(true);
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
      <div className="flex flex-wrap items-center gap-x-5 gap-y-2 text-sm">
        {next.href ? (
          <Link href={next.href} className="text-brand font-semibold hover:underline">
            Ir para: {next.title}
          </Link>
        ) : (
          <button
            type="button"
            onClick={() => setQuotes(true)}
            disabled={status.kind === "loading"}
            className="text-brand font-semibold hover:underline disabled:opacity-60"
          >
            Ligar as cotações
          </button>
        )}
        {next.id === "check" && (
          <button
            type="button"
            onClick={() => {
              write(checkedKey, "yes");
              setChecked(true);
            }}
            className="text-muted font-medium hover:underline"
          >
            Já conferi
          </button>
        )}
      </div>
    </section>
  );
}
