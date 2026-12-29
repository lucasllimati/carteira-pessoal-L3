"use client";

import { useCallback, useEffect, useId, useState } from "react";

import { MoneyInput } from "@/components/number-input";
import { BTN_SECONDARY, FIELD, LABEL, NOTICE, ROW_LINK } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import {
  type Draft,
  canLink,
  changeOf,
  type LinkDraft,
  linkTo,
  MAX_LINKS,
  type MissingDraft,
  newMissing,
  sumsOf,
  unlinkFrom,
} from "@/lib/entry-editor";
import { placeOf } from "@/lib/card-invoice";
import { entryOf } from "@/lib/entry-name";
import type { FinanceCategory } from "@/lib/finance";
import { formatDate } from "@/lib/format";
import { parseDecimalInput } from "@/lib/forms";
import { leftOf } from "@/lib/reconcile";
import { whenFree } from "@/lib/when-free";

import { MissingForm } from "./entry-missing";

/** Quantas sugestões aparecem antes do "Ver mais". */
const FEW = 5;
const MAX_CREATED = 5;
const typedMoney = (text: string) => parseDecimalInput(text, 2) ?? "0.00";

const REASONS: Record<api.MatchReason, string> = {
  refund: "estorno desta compra",
  shared: "falta receber",
  habit: "como da outra vez",
  amount: "o valor combina",
};
/** Quanto espera depois da última tecla para buscar. */
const TYPING_MS = 350;

/** Um caminho para achar o outro lado, com uma frase do que ele faz. */
function Way({
  title,
  text,
  disabled = false,
  onClick,
}: {
  title: string;
  text: string;
  disabled?: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      disabled={disabled}
      onClick={onClick}
      className="border-line hover:bg-mist focus-visible:outline-brand min-h-11 rounded-xl border p-3 text-left text-sm focus-visible:outline-2 disabled:opacity-60"
    >
      <span className="text-brand block font-semibold">{title}</span>
      <span className="text-muted block">{text}</span>
    </button>
  );
}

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
  accounts,
  categories,
  subcategories,
  brl,
  onSubcategories,
  onSettle,
  onSaveFirst,
}: {
  /** Nulo: ainda não foi salvo, então não há o que procurar. */
  id: string | null;
  draft: Draft;
  /** As ligações gravadas: a que foi tirada volta para a lista de escolher. */
  saved: LinkDraft[];
  set: (patch: Partial<Draft>) => void;
  money: (value: string) => string;
  /** As da mesma moeda, para o lançamento que falta. */
  accounts: api.FinanceAccount[];
  categories: FinanceCategory[];
  subcategories: api.Subcategory[];
  brl: boolean;
  onSubcategories: () => Promise<void>;
  /** Abre o acerto: vários gastos da mesma pessoa de uma vez. */
  onSettle?: () => void;
  /** Salva e continua aqui, para procurar entre os que já estão no app. */
  onSaveFirst?: () => void;
}) {
  const key = useId();
  const out = draft.direction === "out";
  const [typed, setTyped] = useState("");
  const [search, setSearch] = useState("");
  const [all, setAll] = useState(false);
  /** A ligação que virou compra separada: volta se a pessoa desistir. */
  const [taken, setTaken] = useState<LinkDraft | null>(null);
  useEffect(() => {
    const timer = setTimeout(() => setSearch(typed.trim()), TYPING_MS);
    return () => clearTimeout(timer);
  }, [typed]);
  const load = useCallback(
    async () => ({
      search,
      ...(id === null
        ? { items: [], more: false }
        : await whenFree(() => api.getMatches(id, search))),
    }),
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
  const listed =
    search !== "" || all ? found : found.filter((f) => canLink(draft, f.other)).slice(0, FEW);
  /** Abre o formulário do que falta; a compra começa no cartão, se houver um. */
  function start(from: Draft, more: Partial<MissingDraft> = {}) {
    const card = out ? undefined : accounts.find((a) => a.kind === "credit_card");
    const account_id = (card ?? accounts.find((a) => a.id === draft.account_id) ?? accounts[0])?.id;
    set({
      links: from.links,
      missing: newMissing(from, { account_id: account_id ?? "", ...more }),
    });
  }

  return (
    <>
      {draft.links.length > 0 && (
        <ul className="divide-line divide-y">
          {draft.links.map((link, i) => {
            const { name } = entryOf(link.other);
            return (
              <li key={link.other.id} className="flex flex-wrap items-end gap-x-4 gap-y-2 py-3">
                <div className="min-w-0 flex-1 basis-48 text-sm">
                  <p className="font-medium break-words">{name}</p>
                  <p className="text-muted">
                    {[
                      formatDate(link.other.posted_on),
                      placeOf(link.other, accounts),
                      `cabem até ${money(link.room)}`,
                    ]
                      .filter(Boolean)
                      .join(" · ")}
                  </p>
                  {link.payer && <p>Pagou o que {link.payer.person.who || "a pessoa"} devia.</p>}
                  {out && changeOf(link) !== null && (
                    <p className="text-muted">
                      Os {money(changeOf(link) ?? "0.00")} a mais são troco: não ficam pendentes.
                    </p>
                  )}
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
                  onClick={() => set(unlinkFrom(draft, i))}
                  className={ROW_LINK}
                >
                  Tirar<span className="sr-only"> {name}</span>
                </button>
                {!out && link.other.transfer_id === null && draft.missing === null && (
                  <button
                    type="button"
                    onClick={() => {
                      const links = draft.links.filter((_, j) => j !== i);
                      setTaken(link);
                      start(
                        { ...draft, links },
                        {
                          within: true,
                          payment: {
                            id: link.other.id,
                            name,
                            posted_on: link.other.posted_on,
                            room: link.room,
                          },
                        },
                      );
                    }}
                    className={`${ROW_LINK} -mt-2 -ml-3 basis-full text-left`}
                  >
                    É a fatura inteira? Separar só a compra
                    <span className="sr-only"> de {name}</span>
                  </button>
                )}
              </li>
            );
          })}
        </ul>
      )}
      {draft.created.length > 0 && (
        <ul aria-label="Novos, criados ao salvar" className="divide-line divide-y">
          {draft.created.map((item, i) => (
            <li key={i} className="flex items-center gap-3 py-3 text-sm">
              <div className="min-w-0 flex-1">
                <p className="font-medium break-words">{item.name}</p>
                <p className="text-muted">
                  {[
                    formatDate(item.posted_on),
                    accounts.find((a) => a.id === item.account_id)?.name,
                    item.within && item.payment && `sai de ${item.payment.name}`,
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                </p>
                <span className="bg-gain/10 text-gain mt-0.5 inline-block rounded-full px-2 py-0.5 text-xs font-medium">
                  Novo: entra ao salvar
                </span>
              </div>
              <span className="shrink-0 tabular-nums">{money(typedMoney(item.amount))}</span>
              <button
                type="button"
                onClick={() => set({ created: draft.created.filter((_, j) => j !== i) })}
                className={ROW_LINK}
              >
                Tirar<span className="sr-only"> {item.name}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {(draft.links.length > 0 || draft.created.length > 0) && sums && (
        <p role="status" className={NOTICE}>
          {sums.own.startsWith("-")
            ? `A soma passa em ${money(sums.own.slice(1))}: diminua o valor de uma ligação.`
            : out
              ? `Voltaram ${money(sums.linked)} de ${money(sums.value)}. ${sums.own === "0.00" ? "Nada fica para você" : `Ficam ${money(sums.own)} seus`}.`
              : `${money(sums.linked)} de ${money(sums.value)} são devolução. ${sums.own === "0.00" ? "Não sobra nada" : `Sobram ${money(sums.own)}`}.`}
        </p>
      )}
      {draft.missing ? (
        <MissingForm
          draft={draft}
          value={draft.missing}
          accounts={accounts}
          categories={categories}
          subcategories={subcategories}
          money={money}
          brl={brl}
          onChange={(missing) => set({ missing })}
          onAdd={() => {
            if (draft.missing) set({ created: [...draft.created, draft.missing], missing: null });
            setTaken(null);
          }}
          onCancel={() => {
            set({ missing: null, ...(taken ? { links: [...draft.links, taken] } : {}) });
            setTaken(null);
          }}
          onSubcategories={onSubcategories}
        />
      ) : (
        !full && (
          <div className="grid gap-2 sm:grid-cols-2">
            <Way
              title={out ? "Lançar a entrada que falta" : "Lançar a compra que falta"}
              text={
                out
                  ? "Recebeu em dinheiro ou fora do app."
                  : "Com data e detalhes, avulsa ou no cartão."
              }
              disabled={draft.created.length >= MAX_CREATED || accounts.length === 0}
              onClick={() => start(draft)}
            />
            {!out && onSettle && (
              <Way
                title="Uma pessoa me devia"
                text="Marque o que falta receber, ou lance na hora."
                onClick={onSettle}
              />
            )}
          </div>
        )
      )}
      {!draft.missing && id === null && (
        <button
          type="button"
          disabled={!onSaveFirst}
          onClick={onSaveFirst}
          className={`${BTN_SECONDARY} self-start`}
        >
          {out ? "Salvar e procurar a entrada" : "Salvar e procurar o gasto"}
        </button>
      )}
      {!draft.missing && id !== null && (
        <>
          <div>
            <label htmlFor={key} className={LABEL}>
              {out
                ? "Quais entradas devolveram este gasto?"
                : "Quais gastos este dinheiro devolve?"}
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
          {listed.length > 0 && (
            <ul
              aria-label={out ? "Entradas para ligar" : "Gastos para ligar"}
              aria-busy={stale}
              // Rola com o teclado também.
              tabIndex={0}
              className={`divide-line focus-visible:outline-brand max-h-64 divide-y overflow-y-auto focus-visible:outline-2 lg:max-h-96 ${stale ? "opacity-40" : ""}`}
            >
              {listed.map(({ other, room, reason }) => {
                const { name, how } = entryOf(other);
                return (
                  <li key={other.id} className="flex items-center gap-3 py-2 text-sm">
                    <div className="min-w-0 flex-1">
                      <p className="font-medium break-words">{name}</p>
                      <p className="text-muted">
                        {[formatDate(other.posted_on), placeOf(other, accounts), how]
                          .filter(Boolean)
                          .join(" · ")}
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
                      disabled={stale || !canLink(draft, other) || draft.links.length >= MAX_LINKS}
                      onClick={() => set(linkTo(draft, other, room))}
                      className={ROW_LINK}
                    >
                      Ligar<span className="sr-only"> {name}</span>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
          {!full && listed.length < found.length && (
            <button type="button" onClick={() => setAll(true)} className={`${ROW_LINK} self-start`}>
              Ver mais {found.length - listed.length}
            </button>
          )}
          {listed.some((f) => !canLink(draft, f.other)) && (
            <p className="text-muted text-xs">
              {draft.people.length > 1
                ? "Não deu para saber quem pagou. Escreva o nome da pessoa como aparece na entrada, ou diminua quanto ela deve."
                : "O valor inteiro já está ligado. Para ligar outro, diminua um deles."}
            </p>
          )}
          {state.kind === "ready" && state.data.more && listed.length === found.length && (
            <p className="text-muted text-xs">
              Aqui estão os mais perto da data. Busque para achar os outros.
            </p>
          )}
        </>
      )}
    </>
  );
}
