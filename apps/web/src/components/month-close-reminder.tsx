"use client";

import Link from "next/link";
import { useSyncExternalStore } from "react";

import { formatMonthLong } from "@/lib/format";
import { todayIso } from "@/lib/forms";
import { closeReminder } from "@/lib/month-close";
import { BTN_PRIMARY, CARD } from "./ui";

const noop = () => () => {};

const capitalize = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

/**
 * Atalho da Visão geral para o Fechamento do mês nos 10 primeiros dias (plano
 * 2026-12-11, 8.2): o mês passado já fechou e vale olhar o resumo. No servidor e na
 * hidratação, nada (a data é a do navegador).
 */
export function MonthCloseReminder() {
  const month = useSyncExternalStore(
    noop,
    () => closeReminder(todayIso()),
    () => null,
  );
  if (month === null) return null;
  return (
    <section
      aria-labelledby="fechar-mes"
      className={`${CARD} text-sm sm:flex-row sm:items-center sm:justify-between`}
    >
      <div className="flex flex-col gap-1">
        <h2 id="fechar-mes" className="font-semibold">
          {capitalize(formatMonthLong(month))} fechou
        </h2>
        <p className="text-muted">
          Veja num lugar só o que você aportou, quanto rendeu, os proventos e os gastos do mês.
        </p>
      </div>
      <Link href="/fechamento" className={`${BTN_PRIMARY} self-start`}>
        Ver o fechamento
      </Link>
    </section>
  );
}
