"use client";

import { useState } from "react";

import { PriceInput, QuantityInput } from "@/components/number-input";
import * as api from "@/lib/api";
import {
  draftInput,
  type EventDraft,
  eventKey,
  eventReason,
  newDraft,
  searchGaps,
} from "@/lib/event-search";
import { formatDate } from "@/lib/format";
import { count, pick } from "@/lib/plural";

import { FIELD, LABEL, PRIMARY } from "./trade-form";
import { BTN_SECONDARY } from "./ui";

type State =
  { kind: "idle" } | { kind: "busy"; saving: boolean } | { kind: "ready"; result: api.EventSearch };

const KIND = { bonus: "Bonificação", split: "Desdobro", reverse_split: "Grupamento" } as const;

/**
 * "Buscar eventos que faltam" (ADR 0031): só pelo clique, na B3 e no histórico do Yahoo. A
 * lista vem com a quantidade calculada; nada entra antes de a pessoa conferir e lançar.
 */
export function EventSearch({
  hidden,
  onSaved,
}: {
  hidden: boolean;
  onSaved: () => Promise<void>;
}) {
  const [state, setState] = useState<State>({ kind: "idle" });
  const [drafts, setDrafts] = useState<Record<string, EventDraft>>({});
  const [message, setMessage] = useState<{ text: string; bad: boolean } | null>(null);
  const busy = state.kind === "busy";

  const load = async () => {
    const result = await api.searchCorporateEvents();
    setDrafts(Object.fromEntries(result.items.map((item) => [eventKey(item), newDraft(item)])));
    setState({ kind: "ready", result });
  };

  const fail = (error: unknown, prefix = "") => {
    const text = error instanceof Error ? error.message : "Não foi possível agora.";
    setMessage({ text: prefix + text, bad: true });
  };

  const run = async () => {
    setMessage(null);
    setState({ kind: "busy", saving: false });
    try {
      await load();
    } catch (error) {
      setState({ kind: "idle" });
      fail(error);
    }
  };

  const save = async (result: api.EventSearch) => {
    const inputs: api.CorporateEventInput[] = [];
    for (const item of result.items) {
      const draft = drafts[eventKey(item)];
      if (!draft?.chosen) continue;
      const built = draftInput(item, draft);
      if ("error" in built) {
        setMessage({ text: built.error, bad: true });
        return;
      }
      inputs.push(built.input);
    }
    setMessage(null);
    setState({ kind: "busy", saving: true });
    let saved = 0;
    let failure: unknown = null;
    try {
      // Um por vez e na ordem das datas: o que já entrou fica, se um deles for recusado.
      for (const input of inputs) {
        await api.createCorporateEvent(input);
        saved += 1;
      }
    } catch (error) {
      failure = error;
    }
    const done = `${count(saved, "evento")} ${pick(saved, "lançado", "lançados")}.`;
    try {
      if (saved > 0) await onSaved();
      await load();
      if (failure === null) setMessage({ text: done, bad: false });
      else fail(failure, saved > 0 ? `${done} O seguinte não entrou: ` : "");
    } catch (error) {
      setState({ kind: "idle" });
      fail(failure ?? error, saved > 0 ? `${done} ` : "");
    }
  };

  const change = (key: string, part: Partial<EventDraft>) =>
    setDrafts((now) => {
      const draft = now[key];
      return draft ? { ...now, [key]: { ...draft, ...part } } : now;
    });

  const chosen = Object.values(drafts).filter((draft) => draft.chosen).length;

  return (
    <div className="bg-surface flex flex-col gap-3 rounded-2xl p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="max-w-prose">
          <h3 className="font-semibold">Eventos que faltam</h3>
          <p className="text-muted text-sm">
            O extrato às vezes não traz a bonificação ou o desdobro, por exemplo com ações alugadas.
            A busca procura na B3 e no histórico do Yahoo Finance e mostra o que falta lançar. Envia
            só os códigos dos ativos.
          </p>
        </div>
        <button type="button" disabled={busy} onClick={() => void run()} className={BTN_SECONDARY}>
          {state.kind === "busy" && !state.saving ? "Buscando…" : "Buscar eventos"}
        </button>
      </div>
      {state.kind === "ready" && (
        <EventResults
          result={state.result}
          drafts={drafts}
          hidden={hidden}
          chosen={chosen}
          onChange={change}
          onSave={() => void save(state.result)}
        />
      )}
      <p
        role="status"
        className={`text-sm empty:hidden ${message?.bad ? "text-loss" : "text-gain"}`}
      >
        {state.kind === "busy" && state.saving ? "Lançando…" : message?.text}
      </p>
    </div>
  );
}

/** O resultado da busca: o que falta, linha a linha, e o que não deu para conferir. */
export function EventResults({
  result,
  drafts,
  hidden,
  chosen,
  onChange,
  onSave,
}: {
  result: api.EventSearch;
  drafts: Record<string, EventDraft>;
  hidden: boolean;
  chosen: number;
  onChange: (key: string, part: Partial<EventDraft>) => void;
  onSave: () => void;
}) {
  const gaps = searchGaps(result);
  return (
    <>
      {gaps.map((gap) => (
        <p key={gap} className="bg-warn-bg text-warn-ink rounded-xl p-3 text-sm">
          {gap}
        </p>
      ))}
      {result.items.length === 0 ? (
        <p className="text-sm">Nenhum evento faltando no que deu para conferir.</p>
      ) : (
        <form
          noValidate
          className="flex flex-col gap-3"
          onSubmit={(event) => {
            event.preventDefault();
            onSave();
          }}
        >
          <ul className="divide-line divide-y" aria-label="Eventos que faltam">
            {result.items.map((item) => (
              <EventRow
                key={eventKey(item)}
                item={item}
                draft={drafts[eventKey(item)] ?? newDraft(item)}
                hidden={hidden}
                onChange={(part) => onChange(eventKey(item), part)}
              />
            ))}
          </ul>
          <p className="text-muted text-xs">
            Confira antes de lançar: a quantidade usa a posição que está na carteira. O valor por
            ação da bonificação está no aviso aos acionistas da empresa e entra no preço médio; em
            branco, fica pendente.
          </p>
          <button type="submit" disabled={chosen === 0} className={`${PRIMARY} self-start`}>
            {chosen === 0 ? "Escolha um evento" : `Lançar ${count(chosen, "evento")}`}
          </button>
        </form>
      )}
    </>
  );
}

function EventRow({
  item,
  draft,
  hidden,
  onChange,
}: {
  item: api.MissingEvent;
  draft: EventDraft;
  hidden: boolean;
  onChange: (part: Partial<EventDraft>) => void;
}) {
  const name = `${item.ticker} em ${formatDate(item.ex_date)}`;
  // Lá fora só há desdobro e grupamento; aqui o Yahoo não diz se é bonificação ou desdobro.
  const guessed = !item.sure && item.kind !== "reverse_split" && item.currency === "BRL";
  return (
    <li className="flex flex-col gap-3 py-3">
      <label className="flex items-start gap-2 text-sm">
        <input
          type="checkbox"
          checked={draft.chosen}
          onChange={(event) => onChange({ chosen: event.target.checked })}
          className="accent-brand mt-1"
        />
        <span>
          <span className="font-semibold">
            {item.ticker} {KIND[draft.kind]}
          </span>{" "}
          em {formatDate(item.ex_date)}
          <span className="text-muted block text-xs">{eventReason(item, hidden)}</span>
          {guessed && (
            <span className="text-muted block text-xs">
              O tipo é estimado pela proporção: confira no aviso da empresa.
            </span>
          )}
        </span>
      </label>
      {draft.chosen && (
        <div className="grid gap-3 sm:grid-cols-3">
          {guessed && (
            <label className={LABEL}>
              Tipo
              <select
                aria-label={`Tipo de ${name}`}
                value={draft.kind}
                onChange={(event) => onChange({ kind: event.target.value as EventDraft["kind"] })}
                className={FIELD}
              >
                <option value="bonus">{KIND.bonus}</option>
                <option value="split">{KIND.split}</option>
              </select>
            </label>
          )}
          <label className={LABEL}>
            {draft.kind === "reverse_split" ? "Quantidade nova" : "Ações recebidas"}
            <QuantityInput
              type={hidden ? "password" : "text"}
              autoComplete="off"
              aria-label={`Quantidade de ${name}`}
              value={draft.quantity}
              onChange={(event) => onChange({ quantity: event.target.value })}
              className={FIELD}
            />
          </label>
          {draft.kind === "bonus" && (
            <label className={LABEL}>
              Valor por ação (opcional)
              <PriceInput
                aria-label={`Valor por ação de ${name}`}
                placeholder="Ex.: 13,56"
                value={draft.cost}
                onChange={(event) => onChange({ cost: event.target.value })}
                className={FIELD}
              />
            </label>
          )}
        </div>
      )}
    </li>
  );
}
