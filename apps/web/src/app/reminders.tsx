"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { usePortfolio } from "@/components/portfolio-provider";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { dailyEvents, eventReminders } from "@/lib/daily-events";
import { todayIso } from "@/lib/forms";
import { type Reminder, reminders } from "@/lib/reminders";
import { statementReminder } from "@/lib/statement-reminder";

const load = () =>
  Promise.all([api.listPurchaseReasons(), api.listWarranties(), api.listImports()]);

/** Os da B3 chegam depois, sem segurar o resto; só com as cotações ligadas (ADR 0048). */
function useEventReminders(): Reminder[] {
  const { quotes, session, activePortfolioId } = usePortfolio();
  const email = session.kind === "signed-in" ? session.account.email : null;
  const [found, setFound] = useState<{ key: string; items: Reminder[] } | null>(null);
  const key = `${email}|${activePortfolioId ?? ""}`;
  useEffect(() => {
    if (!quotes || email === null) return;
    let current = true;
    dailyEvents(email).then(
      (result) => current && setFound({ key, items: eventReminders(result) }),
      () => undefined, // Lançamentos mostra o que não respondeu
    );
    return () => {
      current = false;
    };
  }, [quotes, email, key]);
  return quotes && found?.key === key ? found.items : [];
}

/** Garantia perto de acabar e motivo de compra para reler, em "Próximos 7 dias". Sem nada, some. */
export function Reminders() {
  const { state } = useResource(load);
  const events = useEventReminders();
  // Um lembrete que não carregou não vale um erro na Visão geral: a tela dele mostra.
  const others: Reminder[] = [];
  if (state.kind === "ready") {
    const [reasons, warranties, imports] = state.data;
    const statement = statementReminder(imports, todayIso());
    if (statement) others.push(statement);
    others.push(...reminders(reasons, warranties, todayIso()));
  }
  return <ReminderList items={[...events, ...others]} />;
}

export function ReminderList({ items }: { items: Reminder[] }) {
  if (items.length === 0) return null;
  return (
    <ul aria-label="Lembretes" className="bg-mist flex flex-col gap-1 rounded-xl p-3 text-sm">
      {items.map((item) => (
        <li key={item.id}>
          <Link href={item.href} className="font-medium underline-offset-2 hover:underline">
            {item.text}
          </Link>
        </li>
      ))}
    </ul>
  );
}
