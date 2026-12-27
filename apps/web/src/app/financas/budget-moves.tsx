"use client";

import { useState } from "react";

import { BTN_SECONDARY, CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import * as api from "@/lib/api";
import { formatMoney, formatMonthLong } from "@/lib/format";
import { budgetMoves } from "@/lib/insights-month";

/** Estourou numa, sobra na outra: um toque acerta os dois orçamentos, só neste mês. */
export function BudgetMoves({
  month,
  lines,
  names,
  hidden,
  onSaved,
}: {
  month: string;
  lines: api.BudgetLine[];
  names: ReadonlyMap<string, string>;
  hidden: boolean;
  onSaved: () => Promise<void>;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Oculto, a lista contaria quem estourou.
  const moves = hidden ? [] : budgetMoves(lines);
  if (moves.length === 0) return null;
  const name = (id: string) => names.get(id) ?? "Categoria";

  async function move(from: string, to: string, amount: string) {
    setBusy(true);
    setError(null);
    try {
      await api.moveBudget(month, from, to, amount);
      await onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu certo.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-labelledby="remanejar" className={CARD}>
      <div>
        <h2 id="remanejar" className={CARD_TITLE}>
          Dá para cobrir o que estourou
        </h2>
        <p className={SUBTITLE}>
          Passa parte do orçamento de uma categoria para outra, só em {formatMonthLong(month)}. O
          valor de todo mês não muda.
        </p>
      </div>
      <ul className="divide-line divide-y text-sm">
        {moves.map(({ from, to, amount }) => (
          <li
            key={to}
            className="flex flex-wrap items-center justify-between gap-3 py-3 first:pt-0 last:pb-0"
          >
            <span className="min-w-0 flex-1 basis-56">
              Tirar{" "}
              <strong className="font-semibold tabular-nums">
                {formatMoney(amount, "BRL", hidden)}
              </strong>{" "}
              de {name(from)} e pôr em {name(to)}
            </span>
            <button
              type="button"
              disabled={busy}
              onClick={() => void move(from, to, amount)}
              className={BTN_SECONDARY}
            >
              Remanejar
              <span className="sr-only">
                {" "}
                de {name(from)} para {name(to)}
              </span>
            </button>
          </li>
        ))}
      </ul>
      <p role="alert" className="text-loss text-sm empty:hidden">
        {error ?? ""}
      </p>
    </section>
  );
}
