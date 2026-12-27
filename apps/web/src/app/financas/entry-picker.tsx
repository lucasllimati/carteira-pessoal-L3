"use client";

import { useCallback, useEffect, useId, useState } from "react";

import { FIELD, LABEL, ROW_LINK } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { entryOf } from "@/lib/entry-name";
import { formatDate, formatMoney } from "@/lib/format";
import { whenFree } from "@/lib/when-free";

/** Quanto espera depois da última tecla para buscar. */
const TYPING_MS = 350;

/** Escolher o lançamento de um valor a receber: o gasto de que veio ou a entrada que pagou. */
export function EntryPicker({
  side,
  amount,
  near,
  hidden,
  busy,
  onPick,
}: {
  side: "expense" | "income";
  /** Texto decimal: só aparece o que cabe neste valor. */
  amount: string;
  near: string;
  hidden: boolean;
  busy: boolean;
  onPick: (item: api.FinanceTransaction) => void;
}) {
  const key = useId();
  const [typed, setTyped] = useState("");
  const [search, setSearch] = useState("");
  useEffect(() => {
    const timer = setTimeout(() => setSearch(typed.trim()), TYPING_MS);
    return () => clearTimeout(timer);
  }, [typed]);
  const load = useCallback(
    () => whenFree(() => api.getReceivableEntries(side, amount, near, search)),
    [side, amount, near, search],
  );
  const { state, reload } = useResource(load);
  const paid = side === "income";

  return (
    <div className="flex flex-col gap-3">
      <label htmlFor={key} className={LABEL}>
        {paid ? "Qual entrada pagou?" : "De qual gasto veio?"}
        <input
          id={key}
          type="search"
          value={typed}
          maxLength={60}
          onChange={(e) => setTyped(e.target.value)}
          // Enter aqui procura; não salva o formulário em volta.
          onKeyDown={(e) => e.key === "Enter" && e.preventDefault()}
          placeholder="Nome ou valor, de qualquer mês"
          className={FIELD}
        />
      </label>
      {state.kind === "loading" && (
        <div role="status" className="bg-mist h-24 animate-pulse rounded-xl">
          <span className="sr-only">Procurando…</span>
        </div>
      )}
      {state.kind === "error" && (
        <p className="text-sm">
          Não deu para procurar agora.{" "}
          <button type="button" onClick={() => void reload()} className={ROW_LINK}>
            Tentar de novo
          </button>
        </p>
      )}
      {state.kind === "ready" && state.data.length === 0 && (
        <p className="text-muted text-sm">
          {search !== ""
            ? "Nada com esse nome ou valor."
            : paid
              ? "Nenhuma entrada em reais, ainda sem ligação, cabe neste valor."
              : "Nenhum gasto em reais comporta este valor."}
        </p>
      )}
      {state.kind === "ready" && state.data.length > 0 && (
        <ul
          aria-label={paid ? "Entradas para escolher" : "Gastos para escolher"}
          // Rola com o teclado também.
          tabIndex={0}
          className="divide-line focus-visible:outline-brand max-h-64 divide-y overflow-y-auto focus-visible:outline-2"
        >
          {state.data.map((item) => {
            const { name, how } = entryOf(item);
            return (
              <li key={item.id} className="flex items-center gap-3 py-2 text-sm">
                <div className="min-w-0 flex-1">
                  <p className="font-medium break-words">{name}</p>
                  <p className="text-muted">
                    {[formatDate(item.posted_on), how].filter(Boolean).join(" · ")}
                  </p>
                </div>
                <span className="shrink-0 tabular-nums">
                  {formatMoney(item.amount.replace("-", ""), item.currency, hidden)}
                </span>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => onPick(item)}
                  className={ROW_LINK}
                >
                  Escolher<span className="sr-only"> {name}</span>
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
