"use client";

import { useState } from "react";

import { Skeleton } from "@/components/card";
import { StatRow } from "@/components/charts/stat-row";
import { DecisionForm } from "@/components/decision-form";
import { DecisionList } from "@/components/decision-list";
import { LoadError } from "@/components/load-error";
import { usePortfolio } from "@/components/portfolio-provider";
import { BTN_PRIMARY, CARD, CARD_TITLE, CHIP, SUBTITLE } from "@/components/ui";
import { useDecisions } from "@/components/use-decisions";
import * as api from "@/lib/api";
import { decisionGroups, decisionStats, withoutReason } from "@/lib/decisions";
import { todayIso } from "@/lib/forms";

/** Quantos ativos sem motivo aparecem antes do "mais N". */
const SHOWN = 12;

/** O que a pessoa decidiu e por quê, a espera antes de agir e como cada decisão se saiu. */
export function DecisionsView() {
  const { data } = usePortfolio();
  const { state, reload, busy, error, run } = useDecisions();
  if (state.kind === "loading")
    return <Skeleton label="Carregando o diário…" className="h-[32rem]" />;
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  return (
    <Diary
      items={state.data}
      owned={(data?.positions ?? []).map((position) => position.ticker)}
      busy={busy}
      error={error}
      run={run}
    />
  );
}

export function Diary({
  items,
  owned,
  busy,
  error,
  run,
}: {
  items: readonly api.PurchaseReason[];
  owned: readonly string[];
  busy: boolean;
  error: string | null;
  run: (action: () => Promise<unknown>) => Promise<boolean>;
}) {
  /** O ativo do formulário aberto; vazio = a pessoa escreve o código. */
  const [writing, setWriting] = useState<string | null>(null);
  const [all, setAll] = useState(false);
  const groups = decisionGroups(items, todayIso());
  const stats = decisionStats(items);
  const missing = withoutReason(owned, items);
  const act = async (action: () => Promise<unknown>) => void (await run(action));
  const lists = [
    {
      id: "em-espera",
      title: "Em espera",
      note: "Pensadas com calma: quando o prazo acaba, você diz se fez ou desistiu.",
      items: groups.waiting,
    },
    {
      id: "para-rever",
      title: "Para rever agora",
      note: "O motivo ainda vale? Se não vale mais, talvez o ativo também não.",
      items: groups.due,
    },
    {
      id: "decisoes",
      title: "Decisões anotadas",
      note: "Da mais nova para a mais antiga.",
      items: groups.rest,
    },
  ].filter((list) => list.items.length > 0);
  return (
    <div className="flex flex-col gap-6">
      <h1 className="sr-only">Diário de decisões</h1>
      <section aria-labelledby="diario" className={CARD}>
        <div>
          <h2 id="diario" className={CARD_TITLE}>
            Por que eu decidi assim
          </h2>
          <p className={SUBTITLE}>
            Anote o motivo antes de agir. Meses depois, dá para ver se a decisão foi boa, e não só
            se o preço ajudou.
          </p>
        </div>
        {stats.total > 0 && (
          <StatRow
            stats={[
              { label: "Decisões anotadas", value: stats.total },
              {
                label: "Já revistas",
                value: stats.reviewed,
                note: stats.reviewed > 0 ? `${stats.right} bem decididas` : undefined,
              },
              ...(stats.hadWait > 0
                ? [
                    {
                      label: "Esperou até o fim",
                      value: `${stats.waited} de ${stats.hadWait}`,
                      note: "antes de agir",
                    },
                  ]
                : []),
              ...(stats.dropped > 0
                ? [{ label: "Desistiu no caminho", value: stats.dropped }]
                : []),
            ]}
          />
        )}
        {writing === null ? (
          <button
            type="button"
            onClick={() => setWriting("")}
            className={`${BTN_PRIMARY} self-start`}
          >
            Anotar uma decisão
          </button>
        ) : (
          <DecisionForm
            key={writing}
            ticker={writing}
            options={owned}
            day={todayIso()}
            busy={busy}
            onCancel={() => setWriting(null)}
            onSave={async (body) => {
              if (await run(() => api.addPurchaseReason(body))) setWriting(null);
            }}
          />
        )}
        <p role="alert" className="text-loss text-sm empty:hidden">
          {error ?? ""}
        </p>
        {missing.length > 0 && (
          <div className="flex flex-col gap-2">
            <h3 className="font-semibold">Ativos sem motivo escrito</h3>
            <p className="text-muted text-sm">Escolha um para escrever por que você o tem.</p>
            <div className="flex flex-wrap gap-2">
              {(all ? missing : missing.slice(0, SHOWN)).map((ticker) => (
                <button
                  key={ticker}
                  type="button"
                  aria-pressed={writing === ticker}
                  onClick={() => setWriting(ticker)}
                  className={CHIP}
                >
                  {ticker}
                </button>
              ))}
              {!all && missing.length > SHOWN && (
                <button type="button" onClick={() => setAll(true)} className={CHIP}>
                  mais {missing.length - SHOWN}
                </button>
              )}
            </div>
          </div>
        )}
      </section>
      {lists.map((list) => (
        <section key={list.id} aria-labelledby={list.id} className={CARD}>
          <div>
            <h2 id={list.id} className={CARD_TITLE}>
              {list.title}
            </h2>
            <p className={SUBTITLE}>{list.note}</p>
          </div>
          <DecisionList items={list.items} showTicker busy={busy} run={act} />
        </section>
      ))}
    </div>
  );
}
