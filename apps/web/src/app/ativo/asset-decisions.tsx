"use client";

import Link from "next/link";
import { useState } from "react";

import { Pulse } from "@/components/card";
import { DecisionForm } from "@/components/decision-form";
import { DecisionList } from "@/components/decision-list";
import { LoadError } from "@/components/load-error";
import { BTN_LINK, BTN_SECONDARY, CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import { useDecisions } from "@/components/use-decisions";
import * as api from "@/lib/api";
import { todayIso } from "@/lib/forms";

/** O diário de decisões deste ativo: por que comprou, vendeu ou manteve, e o que faria vender. */
export function AssetDecisions({ ticker, lastBuy }: { ticker: string; lastBuy: string | null }) {
  const { state, reload, busy, error, run } = useDecisions();
  const [writing, setWriting] = useState(false);
  const mine = state.kind === "ready" ? state.data.filter((item) => item.ticker === ticker) : [];
  return (
    <section aria-labelledby="por-que-comprei" className={`${CARD} min-w-0`}>
      <div>
        <h2 id="por-que-comprei" className={CARD_TITLE}>
          Por que comprei ou vendi
        </h2>
        <p className={SUBTITLE}>
          Escreva o motivo na hora de decidir. Em seis meses o app lembra você de reler. Todas as
          decisões ficam no{" "}
          <Link href="/decisoes" className={BTN_LINK}>
            diário
          </Link>
          .
        </p>
      </div>
      {state.kind === "loading" && (
        <Pulse label="Carregando as decisões…" className="bg-mist h-20 rounded-xl" />
      )}
      {state.kind === "error" && <LoadError message={state.message} onRetry={reload} />}
      {state.kind === "ready" && (
        <>
          {mine.length > 0 && (
            <DecisionList
              items={mine}
              showTicker={false}
              busy={busy}
              run={async (action) => void (await run(action))}
            />
          )}
          {writing ? (
            <DecisionForm
              ticker={ticker}
              day={lastBuy ?? todayIso()}
              busy={busy}
              onCancel={() => setWriting(false)}
              onSave={async (body) => {
                if (await run(() => api.addPurchaseReason(body))) setWriting(false);
              }}
            />
          ) : (
            <button
              type="button"
              onClick={() => setWriting(true)}
              className={`${BTN_SECONDARY} self-start`}
            >
              Anotar uma decisão
            </button>
          )}
          <p role="alert" className="text-loss text-sm empty:hidden">
            {error ?? ""}
          </p>
        </>
      )}
    </section>
  );
}
