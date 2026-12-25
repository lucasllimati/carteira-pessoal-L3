"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { usePortfolio } from "@/components/portfolio-provider";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { portfolioFirstSteps } from "@/lib/portfolio-steps";
import { ownerTag } from "@/lib/start-screen";
import { StepsCard } from "./steps-card";
import { BTN_LINK } from "./ui";

const DISMISSED = "carteira:portfolio-first-steps";
const CHECKED = "carteira:portfolio-checked";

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
  const steps =
    goals.state.kind === "ready"
      ? portfolioFirstSteps({
          checked,
          goals: classTargets || goals.state.data.length > 0,
          quotes,
        })
      : null;
  const finished = steps !== null && steps.every((step) => step.done);
  // Tudo feito: guarda, para a próxima visita não reservar a linha à toa.
  useEffect(() => {
    if (finished) write(dismissedKey, "off");
  }, [finished, dismissedKey]);
  if (dismissed || goals.state.kind === "error") return null;
  const next = steps?.find((step) => !step.done);
  return (
    <StepsCard
      steps={steps}
      onDismiss={() => {
        write(dismissedKey, "off");
        setDismissed(true);
      }}
      action={
        next && (
          <>
            {next.href ? (
              <Link href={next.href} className={BTN_LINK}>
                Ir para: {next.title}
              </Link>
            ) : (
              <button
                type="button"
                onClick={() => setQuotes(true)}
                disabled={status.kind === "loading"}
                className={BTN_LINK}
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
                className={BTN_LINK}
              >
                Já conferi
              </button>
            )}
          </>
        )
      }
    />
  );
}
