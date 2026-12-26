"use client";

import Link from "next/link";

import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { todayIso } from "@/lib/forms";
import { type Reminder, reminders } from "@/lib/reminders";

const load = () => Promise.all([api.listPurchaseReasons(), api.listWarranties()]);

/** Garantia perto de acabar e motivo de compra para reler, em "Próximos 7 dias". Sem nada, some. */
export function Reminders() {
  const { state } = useResource(load);
  // Um lembrete que não carregou não vale um erro na Visão geral: a tela dele mostra.
  if (state.kind !== "ready") return null;
  return <ReminderList items={reminders(...state.data, todayIso())} />;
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
