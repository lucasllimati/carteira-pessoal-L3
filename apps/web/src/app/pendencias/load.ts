/** O que a tela Pendências e o número do menu leem: a mesma conta nos dois. */
import { loadNextDays } from "@/app/agenda/load";
import { checkSources, loadSources } from "@/app/em-dia/load";
import { buildAgenda } from "@/lib/agenda";
import * as api from "@/lib/api";
import { staleBoxes } from "@/lib/boxes";
import { concentration } from "@/lib/concentration";
import { isDue } from "@/lib/entry-reminders";
import { dailyEvents, eventReminders } from "@/lib/daily-events";
import { shiftMonth } from "@/lib/finance";
import { formatShare } from "@/lib/format";
import { todayIso } from "@/lib/forms";
import { readInbox } from "@/lib/inbox-folder";
import { type FinancePending, type PendingGroup, pendingGroups } from "@/lib/pending";
import { reminders } from "@/lib/reminders";
import { statementReminder } from "@/lib/statement-reminder";
import { whenFree } from "@/lib/when-free";

const NOTHING: FinancePending = { toResolve: 0, due: 0, found: 0, remind: 0, missing: [] };
/** Até este dia, a conta do fim do mês passado que não veio ainda aparece. */
const LAST_MONTH_UNTIL = 10;

async function financePending(): Promise<FinancePending> {
  const today = todayIso();
  const month = today.slice(0, 7);
  const [summary, due, before, suggestions, reminded] = await Promise.all([
    whenFree(() => api.getFinanceSummary(month)),
    api.getRecurringDue(month),
    Number(today.slice(8)) <= LAST_MONTH_UNTIL ? api.getRecurringDue(shiftMonth(month, -1)) : [],
    whenFree(api.getFinanceSuggestions),
    api.getReminders(),
  ]);
  return {
    toResolve: summary.to_reconcile,
    due: due.filter((item) => item.state === "open" && item.date <= today && !item.missing).length,
    found: suggestions.recurring.filter((item) => item.account_id !== null).length,
    remind: reminded.filter((item) => isDue(item, today)).length,
    missing: [...before, ...due].filter((item) => item.missing),
  };
}

/** Cada parte por si: a que falhar é dita no fim, sem esconder as outras. */
export async function loadPending(quotes: boolean, email: string) {
  const parts = await Promise.allSettled([
    whenFree(() => api.getPortfolioIssues(quotes)),
    quotes ? dailyEvents(email) : Promise.resolve(null),
    loadNextDays(),
    loadSources(),
    api.listPurchaseReasons(),
    api.listWarranties(),
    readInbox(email),
    financePending(),
    api.getConcentrationLimits(),
  ]);
  for (const part of parts) {
    if (part.status === "rejected" && part.reason instanceof api.UnauthorizedError)
      throw part.reason;
  }
  const value = <T>(part: PromiseSettledResult<T>) =>
    part.status === "fulfilled" ? part.value : null;
  const [issues, events, days, sources, reasons, warranties, inbox, finance, limits] = parts;
  const names = [
    "avisos dos ativos",
    "eventos da B3",
    "agenda",
    "fontes",
    "motivos",
    "garantias",
    "pasta",
    "Finanças",
    "limites",
  ];
  return {
    issues: value(issues),
    events: value(events),
    days: value(days),
    sources: value(sources),
    reasons: value(reasons) ?? [],
    warranties: value(warranties) ?? [],
    inbox: value(inbox),
    finance: value(finance) ?? NOTHING,
    limits: value(limits),
    failed: names.filter((_, index) => parts[index].status === "rejected"),
  };
}

function overLimit(
  data: Pick<api.Portfolio, "positions" | "classes"> | null,
  limits: api.ConcentrationLimits | null,
  hidden: boolean,
): string[] {
  if (!data || !limits) return [];
  const mine = { asset: limits.asset_pct, class: limits.class_pct };
  return (["BRL", "USD"] as const).flatMap((currency) => {
    const found = concentration(data.positions, data.classes, currency, mine);
    const named = (name: string, weight: string) =>
      hidden ? name : `${name} com ${formatShare(weight)}`;
    return [
      ...found.assets.map((item) => named(item.key, item.weight)),
      ...found.classes.map((item) => named(item.name, item.weight)),
    ];
  });
}

export type PendingData = Awaited<ReturnType<typeof loadPending>>;

export function buildPending(
  found: PendingData,
  {
    darfs,
    data,
    quotes,
    hidden,
    now,
  }: {
    darfs: api.TaxMonth[];
    data: Pick<api.Portfolio, "positions" | "classes"> | null;
    quotes: boolean;
    hidden: boolean;
    now: Date;
  },
): PendingGroup[] {
  const today = todayIso();
  const agenda = found.days ? buildAgenda({ ...found.days, darfs }, today, 7) : { overdue: [] };
  const statement = statementReminder(found.sources?.imports ?? [], today);
  return pendingGroups(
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
      overLimit: overLimit(data, found.limits, hidden),
      staleBoxes: staleBoxes(found.sources?.holdings ?? [], today),
      newFiles: found.inbox?.kind === "open" ? found.inbox.files.length : 0,
    },
    hidden,
  );
}
