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
      className="bg-surface flex flex-col gap-3 rounded-2xl p-5 text-sm sm:flex-row sm:items-center sm:justify-between"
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
        <Link
          href="/analise/simulador"
          className="bg-brand text-on-brand hover:bg-brand-strong focus-visible:outline-brand inline-flex min-h-11 items-center rounded-full px-4 font-semibold focus-visible:outline-2 focus-visible:outline-offset-2"
        >
          Abrir o simulador
        </Link>
        <button
          type="button"
          onClick={dismiss}
          className="border-line hover:bg-mist focus-visible:outline-brand inline-flex min-h-11 items-center rounded-full border px-4 font-medium focus-visible:outline-2 focus-visible:outline-offset-2"
        >
          Já revisei
        </button>
      </div>
    </section>
  );
}
