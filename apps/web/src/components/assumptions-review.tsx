"use client";

import Link from "next/link";
import { useState, useSyncExternalStore } from "react";

import {
  ASSUMPTIONS_REVIEW_KEY,
  assumptionsReviewDue,
  readReviewedYear,
  saveReviewedYear,
  yearMonthInSaoPaulo,
} from "@/lib/assumptions-review";
import { BTN_PRIMARY, BTN_SECONDARY, CARD } from "./ui";

/** "Já revisei" marcado em outra aba também esconde o aviso aqui. */
function subscribe(onChange: () => void) {
  const onStorage = (event: StorageEvent) => {
    if (event.key === ASSUMPTIONS_REVIEW_KEY) onChange();
  };
  window.addEventListener("storage", onStorage);
  return () => window.removeEventListener("storage", onStorage);
}

/**
 * Aviso da Visão geral para revisar as premissas das metas e do simulador (retorno,
 * inflação, aporte e prazo). Sem data de atualização vinda da API, aparece em janeiro,
 * uma vez por ano (`lib/assumptions-review.ts`). No servidor e na hidratação, nada.
 */
export function AssumptionsReview({ updatedAt = null }: { updatedAt?: string | null }) {
  const [dismissed, setDismissed] = useState(false);
  const due = useSyncExternalStore(
    subscribe,
    () => assumptionsReviewDue({ now: new Date(), updatedAt, reviewedYear: readReviewedYear() }),
    () => false,
  );
  if (!due || dismissed) return null;

  const dismiss = () => {
    saveReviewedYear(yearMonthInSaoPaulo(new Date()).year);
    setDismissed(true);
  };

  return (
    <section
      aria-labelledby="revisar-premissas"
      className={`${CARD} text-sm sm:flex-row sm:items-center sm:justify-between`}
    >
      <div className="flex flex-col gap-1">
        <h2 id="revisar-premissas" className="font-semibold">
          Revise as premissas do seu plano
        </h2>
        <p className="text-muted">
          Retorno, inflação, aporte e prazo mudam com o tempo. Vale conferir uma vez por ano.
        </p>
      </div>
      <div className="flex flex-wrap gap-2">
        <Link href="/analise/simulador" className={BTN_PRIMARY}>
          Abrir o simulador
        </Link>
        <button type="button" onClick={dismiss} className={BTN_SECONDARY}>
          Já revisei
        </button>
      </div>
    </section>
  );
}
