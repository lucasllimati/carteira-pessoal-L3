"use client";

import { useCallback, useEffect, useState } from "react";

import { PriceInput, QuantityInput } from "@/components/number-input";
import * as api from "@/lib/api";
import { forgetDailyEvents, searchEvents } from "@/lib/daily-events";
import {
  type CostDraft,
  costInput,
  costSource,
  draftInput,
  type EventDraft,
  eventKey,
  eventReason,
  newCostDraft,
  newDraft,
  searchGaps,
} from "@/lib/event-search";
import { formatDate, formatMoney, formatQuantity } from "@/lib/format";
import { count, pick } from "@/lib/plural";

import { FIELD, LABEL, PRIMARY } from "./trade-form";
import { BTN_SECONDARY } from "./ui";

type State =
  { kind: "idle" } | { kind: "busy"; saving: boolean } | { kind: "ready"; result: api.EventSearch };

const KIND = {
  bonus: "Bonificação",
  split: "Desdobro",
  reverse_split: "Grupamento",
  subscription: "Subscrição",
} as const;

/**
 * "Eventos para confirmar" (ADR 0031 e 0048): o que falta, o custo que falta e as subscrições
 * abertas, da B3, da CVM e do histórico do Yahoo. Com as cotações ligadas (`auto`) busca ao abrir;
 * sem elas, só pelo clique. Nada entra antes de a pessoa conferir e confirmar.
 */
export function EventSearch({
  hidden,
  auto = false,
  email = "",
  revision = 0,
  onSaved,
}: {
  hidden: boolean;
  auto?: boolean;
  email?: string;
  /** Muda quando um evento é mexido fora daqui: a lista confere de novo. */
  revision?: number;
  onSaved: () => Promise<void>;
}) {
  const [state, setState] = useState<State>(
    auto ? { kind: "busy", saving: false } : { kind: "idle" },
  );
  const [drafts, setDrafts] = useState<Record<string, EventDraft>>({});
  const [costs, setCosts] = useState<Record<string, CostDraft>>({});
  const [message, setMessage] = useState<{ text: string; bad: boolean } | null>(null);
  const busy = state.kind === "busy";

  const show = useCallback((result: api.EventSearch) => {
    setDrafts(Object.fromEntries(result.items.map((item) => [eventKey(item), newDraft(item)])));
    setCosts(Object.fromEntries(result.costs.map((c) => [c.event_id, newCostDraft(c)])));
    setState({ kind: "ready", result });
  }, []);

  const load = async () => show(await searchEvents(email));

  useEffect(() => {
    if (!auto) return;
    let current = true;
    searchEvents(email).then(
      (result) => current && show(result),
      // Ninguém pediu esta busca: sem resposta, o botão continua ali.
      () => current && setState({ kind: "idle" }),
    );
    return () => {
      current = false;
    };
  }, [auto, email, revision, show]);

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
    const prices: { id: string; cost: string }[] = [];
    for (const item of result.costs) {
      const draft = costs[item.event_id];
      if (!draft?.chosen) continue;
      const built = costInput(item, draft);
      if ("error" in built) {
        setMessage({ text: built.error, bad: true });
        return;
      }
      prices.push({ id: item.event_id, cost: built.cost });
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
      for (const price of prices) {
        await api.setEventCost(price.id, price.cost);
        saved += 1;
      }
    } catch (error) {
      failure = error;
    }
    const done = `${count(saved, "evento")} ${pick(saved, "confirmado", "confirmados")}.`;
    try {
      if (saved > 0) {
        forgetDailyEvents();
        await onSaved();
      }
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

  const changeCost = (id: string, part: Partial<CostDraft>) =>
    setCosts((now) => (now[id] ? { ...now, [id]: { ...now[id], ...part } } : now));

  const chosen = [...Object.values(drafts), ...Object.values(costs)].filter(
    (draft) => draft.chosen,
  ).length;

  return (
    <div className="bg-surface flex flex-col gap-3 rounded-2xl p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="max-w-prose">
          <h3 className="font-semibold">Eventos para confirmar</h3>
          <p className="text-muted text-sm">
            O que a B3, a CVM e o Yahoo Finance publicaram e ainda falta na sua carteira, já com a
            quantidade e o preço quando existe fonte oficial. Envia só os códigos dos ativos.
            {!auto && " Com as cotações ligadas, a busca roda sozinha."}
          </p>
        </div>
        <button type="button" disabled={busy} onClick={() => void run()} className={BTN_SECONDARY}>
          {state.kind === "busy" && !state.saving
            ? "Buscando…"
            : auto
              ? "Buscar de novo"
              : "Buscar eventos"}
        </button>
      </div>
      {state.kind === "ready" && (
        <EventResults
          result={state.result}
          drafts={drafts}
          hidden={hidden}
          costs={costs}
          chosen={chosen}
          onChange={change}
          onCost={changeCost}
          onSave={() => void save(state.result)}
        />
      )}
      <p
        role="status"
        className={`text-sm empty:hidden ${message?.bad ? "text-loss" : "text-gain"}`}
      >
        {state.kind === "busy" && state.saving ? "Gravando…" : message?.text}
      </p>
    </div>
  );
}

/** O resultado da busca: o que falta, linha a linha, e o que não deu para conferir. */
export function EventResults({
  result,
  drafts,
  costs,
  hidden,
  chosen,
  onChange,
  onCost,
  onSave,
}: {
  result: api.EventSearch;
  drafts: Record<string, EventDraft>;
  costs: Record<string, CostDraft>;
  hidden: boolean;
  chosen: number;
  onChange: (key: string, part: Partial<EventDraft>) => void;
  onCost: (id: string, part: Partial<CostDraft>) => void;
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
      <OpenOffers offers={result.offers} hidden={hidden} />
      {result.items.length + result.costs.length === 0 ? (
        <p className="text-sm">Nada para confirmar no que deu para conferir.</p>
      ) : (
        <form
          noValidate
          className="flex flex-col gap-3"
          onSubmit={(event) => {
            event.preventDefault();
            onSave();
          }}
        >
          <ul className="divide-line divide-y" aria-label="Eventos para confirmar">
            {result.items.map((item) => (
              <EventRow
                key={eventKey(item)}
                item={item}
                draft={drafts[eventKey(item)] ?? newDraft(item)}
                hidden={hidden}
                onChange={(part) => onChange(eventKey(item), part)}
              />
            ))}
            {result.costs.map((item) => (
              <CostRow
                key={item.event_id}
                item={item}
                draft={costs[item.event_id] ?? newCostDraft(item)}
                hidden={hidden}
                onChange={(part) => onCost(item.event_id, part)}
              />
            ))}
          </ul>
          <p className="text-muted text-xs">
            Confira antes de confirmar: a quantidade usa a posição que está na carteira, e o valor
            por ação entra no preço médio. Em branco, o valor da bonificação fica pendente.
          </p>
          <button type="submit" disabled={chosen === 0} className={`${PRIMARY} self-start`}>
            {chosen === 0 ? "Escolha um evento" : `Confirmar ${count(chosen, "evento")}`}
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
            <div className="flex flex-col gap-1">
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
              {item.kind === "bonus" && item.currency === "BRL" && (
                <Source item={{ ...item, kind: "bonus" }} />
              )}
            </div>
          )}
        </div>
      )}
    </li>
  );
}

/** De onde veio o preço e o comunicado oficial. */
function Source({ item }: { item: Pick<api.PendingCost, "kind" | "unit_cost" | "notice_url"> }) {
  return (
    <p className="text-muted text-xs">
      {costSource(item)}
      {item.notice_url && (
        <>
          {" "}
          <a
            href={item.notice_url}
            target="_blank"
            rel="noopener noreferrer"
            className="text-ink font-semibold underline underline-offset-2"
          >
            Abrir o comunicado na CVM
          </a>
        </>
      )}
    </p>
  );
}

/** Evento que já está na carteira sem o custo por ação. */
function CostRow({
  item,
  draft,
  hidden,
  onChange,
}: {
  item: api.PendingCost;
  draft: CostDraft;
  hidden: boolean;
  onChange: (part: Partial<CostDraft>) => void;
}) {
  const name = `${KIND[item.kind].toLowerCase()} de ${item.ticker} em ${formatDate(item.event_date)}`;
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
            {item.ticker} {KIND[item.kind]}
          </span>{" "}
          em {formatDate(item.event_date)}: falta o custo
          <span className="text-muted block text-xs">
            Já está na carteira, com {formatQuantity(item.quantity, hidden)} recebidas.
          </span>
        </span>
      </label>
      <div className="grid gap-1 sm:max-w-sm">
        <label className={LABEL}>
          Custo por ação ou cota
          <PriceInput
            aria-label={`Custo por ação da ${name}`}
            placeholder="Ex.: 13,56"
            value={draft.cost}
            onChange={(event) =>
              onChange({ cost: event.target.value, chosen: event.target.value.trim() !== "" })
            }
            className={FIELD}
          />
        </label>
        <Source item={item} />
      </div>
    </li>
  );
}

/** Subscrições com prazo aberto: só informação, quem exerce é a pessoa, na corretora. */
function OpenOffers({ offers, hidden }: { offers: api.OpenOffer[]; hidden: boolean }) {
  if (offers.length === 0) return null;
  return (
    <section aria-label="Subscrições abertas" className="bg-mist rounded-xl p-3 text-sm">
      <h4 className="font-semibold">Subscrições abertas</h4>
      <ul className="mt-1 flex flex-col gap-2">
        {offers.map((offer) => (
          <li key={`${offer.ticker}|${offer.last_day}`}>
            <span className="font-medium">
              {offer.ticker} a {formatMoney(offer.price, "BRL", false)}, até{" "}
              {formatDate(offer.last_day)}
            </span>
            <span className="text-muted block text-xs">
              Pela sua posição, até {formatQuantity(offer.rights, hidden)}, que somam{" "}
              {formatMoney(offer.total, "BRL", hidden)}. Vale para quem tinha o ativo em{" "}
              {formatDate(offer.com_date)}.
            </span>
          </li>
        ))}
      </ul>
      <p className="text-muted mt-2 text-xs">
        A corretora costuma fechar antes do prazo da B3, e pode haver taxa. O app só avisa: não é
        recomendação.
      </p>
    </section>
  );
}
