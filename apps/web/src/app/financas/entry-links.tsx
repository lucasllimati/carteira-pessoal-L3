"use client";

import { useCallback, useEffect, useId, useState } from "react";

import { MoneyInput } from "@/components/number-input";
import { FIELD, LABEL, NOTICE, ROW_LINK } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import {
  type Draft,
  linkAmount,
  type LinkDraft,
  MAX_LINKS,
  moneyText,
  sumsOf,
} from "@/lib/entry-editor";
import { entryOf } from "@/lib/entry-name";
import { formatDate } from "@/lib/format";
import { leftOf } from "@/lib/reconcile";
import { whenFree } from "@/lib/when-free";

const REASONS: Record<api.MatchReason, string> = {
  refund: "estorno desta compra",
  shared: "falta receber",
  habit: "como da outra vez",
  amount: "o valor combina",
};
/** Quanto espera depois da última tecla para buscar. */
const TYPING_MS = 350;

/**
 * O outro lado das devoluções, de qualquer mês: vários de uma vez, cada um com quanto conta, e
 * a soma na hora. Nada muda até salvar o lançamento.
 */
export function LinksSection({
  id,
  draft,
  saved,
  set,
  money,
  onSettle,
}: {
  id: string;
  draft: Draft;
  /** As ligações gravadas: a que foi tirada volta para a lista de escolher. */
  saved: LinkDraft[];
  set: (patch: Partial<Draft>) => void;
  money: (value: string) => string;
  /** Abre o acerto: vários gastos da mesma pessoa de uma vez. */
  onSettle?: () => void;
}) {
  const key = useId();
  const out = draft.direction === "out";
  const [typed, setTyped] = useState("");
  const [search, setSearch] = useState("");
  useEffect(() => {
    const timer = setTimeout(() => setSearch(typed.trim()), TYPING_MS);
    return () => clearTimeout(timer);
  }, [typed]);
  const load = useCallback(
    async () => ({ search, ...(await whenFree(() => api.getMatches(id, search))) }),
    [id, search],
  );
  const { state, reload } = useResource(load);
  const sums = sumsOf(draft);
  const chosen = new Set(draft.links.map((link) => link.other.id));
  const found = [
    ...saved.map(({ other, room }) => ({ other, room, reason: null })),
    ...(state.kind === "ready"
      ? state.data.items.map(({ transaction, reason }) => ({
          other: transaction,
          room: leftOf(transaction),
          reason,
        }))
      : []),
  ].filter(({ other }) => !chosen.has(other.id));
  const stale = state.kind === "ready" && state.data.search !== typed.trim();
  const full = sums !== null && (sums.own === "0.00" || sums.own.startsWith("-"));

  return (
    <>
      {!out && onSettle && draft.links.length === 0 && (
        <p className={`${NOTICE} flex flex-wrap items-center justify-between gap-3 text-sm`}>
          <span className="min-w-0 flex-1 basis-48">Pagou vários gastos de uma vez?</span>
          <button type="button" onClick={onSettle} className={ROW_LINK}>
            Acertar com a pessoa
          </button>
        </p>
      )}
      {draft.links.length > 0 && (
        <ul className="divide-line divide-y">
          {draft.links.map((link, i) => {
            const { name } = entryOf(link.other);
            return (
              <li key={link.other.id} className="flex flex-wrap items-end gap-x-4 gap-y-2 py-3">
                <div className="min-w-0 flex-1 basis-48 text-sm">
                  <p className="font-medium break-words">{name}</p>
                  <p className="text-muted">
                    {formatDate(link.other.posted_on)} · cabem até {money(link.room)}
                  </p>
                </div>
                <label className={`${LABEL} w-32`}>
                  <span>
                    Quanto<span className="sr-only"> de {name}</span>
                  </span>
                  <MoneyInput
                    value={link.amount}
                    onChange={(e) =>
                      set({
                        links: draft.links.map((other, j) =>
                          j === i ? { ...other, amount: e.target.value } : other,
                        ),
                      })
                    }
                    className={FIELD}
                  />
                </label>
                <button
                  type="button"
                  onClick={() => set({ links: draft.links.filter((_, j) => j !== i) })}
                  className={ROW_LINK}
                >
                  Tirar<span className="sr-only"> {name}</span>
                </button>
              </li>
            );
          })}
        </ul>
      )}
      {draft.links.length > 0 && sums && (
        <p role="status" className={NOTICE}>
          {sums.own.startsWith("-")
            ? `A soma passa em ${money(sums.own.slice(1))}: diminua o valor de uma ligação.`
            : out
              ? `Voltaram ${money(sums.linked)} de ${money(sums.value)}. ${sums.own === "0.00" ? "Nada fica para você" : `Ficam ${money(sums.own)} seus`}.`
              : `${money(sums.linked)} de ${money(sums.value)} são devolução. ${sums.own === "0.00" ? "Não sobra nada" : `Sobram ${money(sums.own)}`}.`}
        </p>
      )}
      <div>
        <label htmlFor={key} className={LABEL}>
          {out ? "Quais entradas devolveram este gasto?" : "Quais gastos este dinheiro devolve?"}
        </label>
        <input
          id={key}
          type="search"
          value={typed}
          maxLength={60}
          onChange={(e) => setTyped(e.target.value)}
          // Enter aqui procura; não salva o lançamento.
          onKeyDown={(e) => e.key === "Enter" && e.preventDefault()}
          placeholder="Nome ou valor, de qualquer mês"
          className={`${FIELD} mt-1.5`}
        />
      </div>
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
      {state.kind === "ready" && found.length === 0 && (
        <p className="text-muted text-sm">
          {search !== ""
            ? "Nada com esse nome ou valor."
            : out
              ? "Nenhuma entrada para ligar."
              : "Nenhum gasto para ligar."}
        </p>
      )}
      {found.length > 0 && (
        <ul
          aria-label={out ? "Entradas para ligar" : "Gastos para ligar"}
          aria-busy={stale}
          // Rola com o teclado também.
          tabIndex={0}
          className={`divide-line focus-visible:outline-brand max-h-64 divide-y overflow-y-auto focus-visible:outline-2 lg:max-h-96 ${stale ? "opacity-40" : ""}`}
        >
          {found.map(({ other, room, reason }) => {
            const { name, how } = entryOf(other);
            return (
              <li key={other.id} className="flex items-center gap-3 py-2 text-sm">
                <div className="min-w-0 flex-1">
                  <p className="font-medium break-words">{name}</p>
                  <p className="text-muted">
                    {[formatDate(other.posted_on), how].filter(Boolean).join(" · ")}
                  </p>
                  {reason && (
                    <span className="bg-gain/10 text-gain mt-0.5 inline-block rounded-full px-2 py-0.5 text-xs font-medium">
                      {REASONS[reason]}
                    </span>
                  )}
                </div>
                <span className="shrink-0 tabular-nums">{money(room)}</span>
                <button
                  type="button"
                  disabled={stale || full || draft.links.length >= MAX_LINKS}
                  onClick={() =>
                    set({
                      links: [
                        ...draft.links,
                        { other, room, amount: moneyText(linkAmount(draft, room)) },
                      ],
                    })
                  }
                  className={ROW_LINK}
                >
                  Ligar<span className="sr-only"> {name}</span>
                </button>
              </li>
            );
          })}
        </ul>
      )}
      {full && draft.links.length > 0 && found.length > 0 && (
        <p className="text-muted text-xs">
          O valor inteiro já está ligado ou dividido. Para ligar outro, diminua um deles.
        </p>
      )}
      {state.kind === "ready" && state.data.more && (
        <p className="text-muted text-xs">
          Aqui estão os mais perto da data. Busque para achar os outros.
        </p>
      )}
    </>
  );
}
