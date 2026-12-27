"use client";

import Link from "next/link";
import { useCallback, useState } from "react";

import { loadNextDays } from "@/app/agenda/load";
import { checkSources, loadSources } from "@/app/em-dia/load";
import { Skeleton } from "@/components/card";
import { useDarfAttention } from "@/components/darf-attention";
import { usePortfolio } from "@/components/portfolio-provider";
import { BTN_SECONDARY, CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import { useScopedResource } from "@/components/use-scoped-resource";
import { buildAgenda } from "@/lib/agenda";
import * as api from "@/lib/api";
import { dailyEvents, eventReminders } from "@/lib/daily-events";
import { todayIso } from "@/lib/forms";
import { readInbox } from "@/lib/inbox-folder";
import { type FinancePending, type PendingGroup, pendingGroups } from "@/lib/pending";
import { count } from "@/lib/plural";
import { reminders } from "@/lib/reminders";
import { statementReminder } from "@/lib/statement-reminder";
import { whenFree } from "@/lib/when-free";

async function financePending(): Promise<FinancePending> {
  const today = todayIso();
  const month = today.slice(0, 7);
  const [summary, due, suggestions] = await Promise.all([
    whenFree(() => api.getFinanceSummary(month)),
    api.getRecurringDue(month),
    whenFree(api.getFinanceSuggestions),
  ]);
  return {
    toResolve: summary.to_reconcile,
    due: due.filter((item) => item.state === "open" && item.date <= today).length,
    found: suggestions.recurring.filter((item) => item.account_id !== null).length,
  };
}

/** Cada parte por si: a que falhar é dita no fim, sem esconder as outras. */
async function load(quotes: boolean, email: string) {
  const parts = await Promise.allSettled([
    whenFree(() => api.getPortfolioIssues(quotes)),
    quotes ? dailyEvents(email) : Promise.resolve(null),
    loadNextDays(),
    loadSources(),
    api.listPurchaseReasons(),
    api.listWarranties(),
    readInbox(email),
    financePending(),
  ]);
  for (const part of parts) {
    if (part.status === "rejected" && part.reason instanceof api.UnauthorizedError)
      throw part.reason;
  }
  const value = <T,>(part: PromiseSettledResult<T>) =>
    part.status === "fulfilled" ? part.value : null;
  const [issues, events, days, sources, reasons, warranties, inbox, finance] = parts;
  const names = [
    "avisos dos ativos",
    "eventos da B3",
    "agenda",
    "fontes",
    "motivos",
    "garantias",
    "pasta",
    "Finanças",
  ];
  return {
    issues: value(issues),
    events: value(events),
    days: value(days),
    sources: value(sources),
    reasons: value(reasons) ?? [],
    warranties: value(warranties) ?? [],
    inbox: value(inbox),
    finance: value(finance) ?? { toResolve: 0, due: 0, found: 0 },
    failed: names.filter((_, index) => parts[index].status === "rejected"),
  };
}

/** Tudo o que espera uma resposta, com o caminho para resolver ao lado. */
export function PendingView() {
  const { data, quotes, hidden, session, activePortfolioId } = usePortfolio();
  const email = session.kind === "signed-in" ? session.account.email : "";
  const read = useCallback(() => load(quotes, email), [quotes, email]);
  const { state } = useScopedResource(read, `${activePortfolioId ?? ""}|${quotes}|${email}`);
  const darf = useDarfAttention();
  const [now] = useState(() => new Date());
  if (state.kind === "loading")
    return <Skeleton label="Juntando as pendências…" className="h-[32rem]" />;
  if (state.kind === "error")
    return (
      <p role="alert" className="text-loss text-sm">
        {state.message}
      </p>
    );
  const found = state.data;
  const today = todayIso();
  const agenda = found.days
    ? buildAgenda({ ...found.days, darfs: darf ? [...darf.past, ...darf.upcoming] : [] }, today, 7)
    : { overdue: [] };
  const statement = statementReminder(found.sources?.imports ?? [], today);
  const groups = pendingGroups(
    {
      issues: found.issues?.items ?? [],
      events: found.events,
      overdue: agenda.overdue,
      sources: found.sources ? checkSources(found.sources, data, quotes, now) : [],
      reminders: [
        ...(statement ? [statement] : []),
        ...(found.events ? eventReminders(found.events).filter((r) => r.id !== "events") : []),
        ...reminders(found.reasons, found.warranties, today),
      ],
      finance: found.finance,
      newFiles: found.inbox?.kind === "open" ? found.inbox.files.length : 0,
    },
    hidden,
  );
  return <PendingList groups={groups} failed={found.failed} quotes={quotes} />;
}

export function PendingList({
  groups,
  failed,
  quotes,
}: {
  groups: PendingGroup[];
  failed: string[];
  quotes: boolean;
}) {
  const total = groups.reduce((sum, group) => sum + group.items.length, 0);
  return (
    <div className="flex flex-col gap-5">
      <h1 className="sr-only">Pendências</h1>
      <p className="text-muted text-sm">
        {total > 0
          ? `${count(total, "pendência")}: o que espera uma resposta sua, num lugar só.`
          : failed.length > 0
            ? "Nada pendente no que deu para conferir."
            : "Nada pendente. Tudo em dia."}
        {!quotes && " Com as cotações desligadas, preços e eventos da B3 não são conferidos."}
      </p>
      {groups.map((group) => (
        <section key={group.id} aria-labelledby={`pendencias-${group.id}`} className={CARD}>
          <h2 id={`pendencias-${group.id}`} className={CARD_TITLE}>
            {group.title}
          </h2>
          <ul className="divide-line divide-y">
            {group.items.map((item) => (
              <li key={item.id} className="flex flex-wrap items-center gap-3 py-3 text-sm">
                <span className="min-w-0 flex-1 basis-56">
                  <span className="font-medium break-words">{item.text}</span>
                  {item.detail && (
                    <span className="text-muted block break-words">{item.detail}</span>
                  )}
                </span>
                <Link
                  href={item.href}
                  aria-label={`${item.action}: ${item.text}`}
                  className={BTN_SECONDARY}
                >
                  {item.action}
                </Link>
              </li>
            ))}
          </ul>
        </section>
      ))}
      {failed.length > 0 && (
        <p role="status" className={SUBTITLE}>
          Não deu para conferir agora: {failed.join(", ")}. Abra a tela de novo em alguns minutos.
        </p>
      )}
    </div>
  );
}
