"use client";

import Link from "next/link";
import { useCallback } from "react";

import { Card, CardHeader, Pulse } from "@/components/card";
import { BTN_LINK } from "@/components/ui";
import { useScopedResource } from "@/components/use-scoped-resource";
import * as api from "@/lib/api";
import { type CheckItem, closeChecklist } from "@/lib/close-checklist";
import { currentMonth, shiftMonth } from "@/lib/finance";
import { todayIso } from "@/lib/forms";
import { count } from "@/lib/plural";
import { statementReminder } from "@/lib/statement-reminder";

/** Cada leitura por si: a que falhar só tira a linha dela. */
async function load(month: string) {
  const [closing, due, imports] = await Promise.allSettled([
    api.getClosing(month),
    api.getRecurringDue(month),
    api.listImports(),
  ]);
  return {
    closing: closing.status === "fulfilled" ? closing.value : null,
    due: due.status === "fulfilled" ? due.value : null,
    imports: imports.status === "fulfilled" ? imports.value : [],
  };
}

/** O que falta conferir no mês que fechou, antes dos números. */
export function CloseChecklist({
  month,
  summary,
  estimatedIncome,
  uncategorized,
}: {
  month: string;
  summary: api.FinanceSummary | null;
  estimatedIncome: boolean;
  uncategorized: boolean;
}) {
  const read = useCallback(() => load(month), [month]);
  const { state } = useScopedResource(read, month);
  if (state.kind === "loading")
    return <Pulse label="Vendo o que falta conferir…" className="h-48 print:hidden" />;
  if (state.kind === "error") return null;
  const last = month === shiftMonth(currentMonth(), -1);
  const items = closeChecklist({
    month,
    summary,
    closing: state.data.closing,
    due: state.data.due,
    statementMissing: last && statementReminder(state.data.imports, todayIso()) !== null,
    estimatedIncome,
    uncategorized,
  });
  return <Checklist items={items} />;
}

export function Checklist({ items }: { items: CheckItem[] }) {
  if (items.length === 0) return null;
  const open = items.filter((item) => !item.done);
  const done = items.filter((item) => item.done);
  return (
    <div className="print:hidden">
      <Card labelledBy="fech-conferir">
        <CardHeader
          id="fech-conferir"
          title={open.length > 0 ? "Falta conferir" : "Tudo conferido"}
          subtitle={
            open.length > 0
              ? `${count(open.length, "ponto")} antes de confiar nos números do mês.`
              : "Os números do mês estão completos."
          }
        />
        {open.length > 0 && (
          <ul className="divide-line divide-y text-sm">
            {open.map((item) => (
              <li key={item.id} className="flex items-center justify-between gap-3 py-2.5">
                <span className="min-w-0">{item.text}</span>
                <Link
                  href={item.href}
                  aria-label={`${item.action}: ${item.text}`}
                  className={BTN_LINK}
                >
                  {item.action}
                </Link>
              </li>
            ))}
          </ul>
        )}
        {done.length > 0 && (
          <p className="text-muted text-sm">
            <span aria-hidden="true">✓ </span>Certo: {done.map((item) => item.text).join(", ")}.
          </p>
        )}
      </Card>
    </div>
  );
}
