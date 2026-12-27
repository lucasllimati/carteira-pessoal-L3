"use client";

import { useState } from "react";

import { BTN_PRIMARY, BTN_SECONDARY, CARD, ROW_ACTION, ROW_LINK } from "@/components/ui";
import type * as api from "@/lib/api";
import { formatMonthLong } from "@/lib/format";
import { count } from "@/lib/plural";

/** Quanto falta resolver no mês, com a fila, as categorias reconhecidas e os outros meses. */
export function ReviewHead({
  data,
  guesses,
  busy,
  onStart,
  onAccept,
  onMonth,
}: {
  data: api.Reconciliation;
  /** Só as que não têm outra pergunta (transferência, devolução). */
  guesses: api.CategoryGuess[];
  busy: boolean;
  onStart: () => void;
  onAccept: (guesses: api.CategoryGuess[]) => void;
  onMonth: (month: string) => void;
}) {
  const total = data.transactions.length;
  const left = data.pending.length;
  return (
    <section aria-label="O que falta resolver" className={CARD}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0 flex-1 basis-56">
          <p role="status" className="font-semibold">
            {total === 0
              ? "Nenhum lançamento neste mês."
              : left === 0
                ? "Tudo resolvido neste mês."
                : `${left === 1 ? "Falta 1" : `Faltam ${left}`} de ${count(total, "lançamento", "lançamentos")}`}
          </p>
          <p className="text-muted text-sm">
            {left === 0
              ? "Todo lançamento já diz o que é."
              : "Diga o que é cada um: gasto, renda, devolução ou dinheiro que só mudou de lugar."}
          </p>
        </div>
        {left > 0 && (
          <button type="button" onClick={onStart} className={`${BTN_PRIMARY} max-sm:w-full`}>
            Resolver um por um
          </button>
        )}
      </div>
      {total > 0 && (
        <div aria-hidden="true" className="bg-mist h-2 overflow-hidden rounded-full">
          <div
            className="bg-brand h-full rounded-full"
            style={{ width: `${((total - left) / total) * 100}%` }}
          />
        </div>
      )}
      <GuessNote guesses={guesses} busy={busy} onAccept={onAccept} />
      <OtherMonths items={data.other_months} onMonth={onMonth} />
    </section>
  );
}

/** Aceitar de uma vez as categorias que o app reconheceu, com o que ele vai fazer à vista. */
export function GuessNote({
  guesses,
  busy,
  onAccept,
}: {
  guesses: api.CategoryGuess[];
  busy: boolean;
  onAccept: (guesses: api.CategoryGuess[]) => void;
}) {
  if (guesses.length < 2) return null;
  const names = [...new Set(guesses.map((g) => g.name))].map((name) => ({
    name,
    size: guesses.filter((g) => g.name === name).length,
  }));
  names.sort((a, b) => b.size - a.size || a.name.localeCompare(b.name, "pt-BR"));
  return (
    <div className="bg-mist flex flex-wrap items-center justify-between gap-3 rounded-xl p-4 text-sm">
      <p className="min-w-0 flex-1 basis-64">
        <strong className="font-semibold">
          O app reconheceu a categoria de {guesses.length} lançamentos.
        </strong>{" "}
        {names.map((n) => `${n.name} (${n.size})`).join(", ")}.
      </p>
      <button
        type="button"
        disabled={busy}
        onClick={() => onAccept(guesses)}
        className={`${BTN_SECONDARY} bg-surface`}
      >
        Aceitar as {guesses.length}
      </button>
    </div>
  );
}

/** Atalhos para os meses, passados ou futuros, que ainda têm o que resolver. */
export function OtherMonths({
  items,
  onMonth,
}: {
  items: api.Reconciliation["other_months"];
  onMonth: (month: string) => void;
}) {
  const [all, setAll] = useState(false);
  if (items.length === 0) return null;
  const newest = [...items].reverse();
  const shown = all ? newest : newest.slice(0, 4);
  return (
    <div className="flex flex-wrap items-center gap-2 text-sm">
      <span className="text-muted">Falta resolver também em</span>
      {shown.map(({ month, count: waiting }) => (
        <button key={month} type="button" onClick={() => onMonth(month)} className={ROW_ACTION}>
          {formatMonthLong(month)} ({waiting})
        </button>
      ))}
      {newest.length > shown.length && (
        <button type="button" onClick={() => setAll(true)} className={ROW_LINK}>
          Mais {count(newest.length - shown.length, "mês", "meses")}
        </button>
      )}
    </div>
  );
}
