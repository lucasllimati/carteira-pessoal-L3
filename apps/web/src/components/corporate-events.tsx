"use client";

import { PriceInput, QuantityInput } from "@/components/number-input";
import { useConfirm } from "@/components/confirm-dialog";
import { useState } from "react";

import * as api from "@/lib/api";
import type { CorporateEventItem, CorporateEventKind } from "@/lib/api";
import type { CurrencyCode } from "@/lib/format";
import { forgetDailyEvents } from "@/lib/daily-events";
import { eventDeleteNote, eventDeleteQuestion } from "@/lib/event-delete";
import { formatDate, formatMoney, formatQuantity } from "@/lib/format";
import { DECIMAL_HINT, parseDecimalInput, todayIso } from "@/lib/forms";
import { count } from "@/lib/plural";
import { deleteAndRefresh } from "@/lib/trade-delete";

import { EventSearch } from "./event-search";
import { LoadError } from "./load-error";
import { Modal } from "./modal";
import { ShowMore } from "./show-more";
import { FIELD, ImportedNote, LABEL, PRIMARY, toField } from "./trade-form";
import { useResource } from "./use-resource";
import { BTN_SECONDARY, ROW_QUIET } from "./ui";
import { Pulse } from "@/components/card";

export const EVENT_LABEL: Record<CorporateEventKind, string> = {
  split: "Desdobro",
  reverse_split: "Grupamento",
  bonus: "Bonificação",
  subscription: "Subscrição",
  amortization: "Amortização de fundo",
};

const QUANTITY_HELP: Record<CorporateEventKind, string> = {
  split: "Ações que você recebeu (como no extrato da B3).",
  reverse_split: "Quantidade que ficou depois do grupamento.",
  bonus: "Ações recebidas na bonificação.",
  subscription: "Ações ou cotas subscritas.",
  amortization: "Cotas que você tinha no fim da data com. Ela não muda.",
};

const COST_HELP =
  "Bonificação: o valor por ação que a empresa informa no aviso aos acionistas. Subscrição: o preço pago por ação ou cota.";

const AMORTIZATION_HELP =
  "Digite só a parte que o comunicado do fundo chama de amortização ou devolução de capital: ela baixa o seu custo. O que o fundo chama de rendimento entra em Proventos. Confira com um contador; regras podem mudar.";

/** Eventos da B3 em Lançamentos: lista, custo pendente, busca do que falta, cadastro manual e edição. */
export function EventsSection({
  hidden,
  auto = false,
  email = "",
  onChanged,
}: {
  hidden: boolean;
  /** Com as cotações ligadas, a busca do que falta roda ao abrir. */
  auto?: boolean;
  email?: string;
  onChanged: () => Promise<void>;
}) {
  const events = useResource(api.listCorporateEvents);
  const [creating, setCreating] = useState(false);
  const [costing, setCosting] = useState<CorporateEventItem | null>(null);
  const [editing, setEditing] = useState<CorporateEventItem | null>(null);
  const [limit, setLimit] = useState(10);
  const [error, setError] = useState<string | null>(null);
  const [revision, setRevision] = useState(0);

  /** Mexeu num evento fora da busca: ela confere de novo, para não oferecer o que já entrou. */
  async function edited() {
    await changed();
    forgetDailyEvents();
    setRevision((n) => n + 1);
  }

  async function changed() {
    setCreating(false);
    setCosting(null);
    setEditing(null);
    await Promise.all([events.reload(), onChanged()]);
  }

  return (
    <section
      id="eventos"
      aria-labelledby="eventos-titulo"
      className="flex scroll-mt-6 flex-col gap-3"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 id="eventos-titulo" className="font-display text-xl font-semibold">
            Eventos da B3
          </h2>
          <p className="text-muted max-w-prose text-sm">
            Desdobros, grupamentos, bonificações e subscrições mudam a quantidade; a amortização de
            um fundo baixa o custo. O extrato da B3 não traz o custo das bonificações e subscrições:
            o app sugere o oficial quando existe, e você confirma.
          </p>
        </div>
        <button type="button" onClick={() => setCreating(true)} className={BTN_SECONDARY}>
          Novo evento
        </button>
      </div>

      <EventSearch
        hidden={hidden}
        auto={auto}
        email={email}
        revision={revision}
        onSaved={changed}
      />

      {events.state.kind === "loading" && (
        <Pulse label="Carregando os eventos…" className="bg-surface h-24 rounded-2xl" />
      )}
      {events.state.kind === "error" && (
        <LoadError message={events.state.message} onRetry={events.reload} />
      )}
      {events.state.kind === "ready" &&
        (events.state.data.length === 0 ? (
          <p className="bg-surface text-muted rounded-2xl p-4 text-sm">
            Nenhum evento. Eles chegam com o extrato de Movimentação da B3, ou você lança à mão.
          </p>
        ) : (
          <EventList
            events={events.state.data}
            limit={limit}
            hidden={hidden}
            onMore={() => setLimit((n) => n + 30)}
            onCost={setCosting}
            onEdit={setEditing}
            onDelete={async (event) => {
              setError(null);
              const outcome = await deleteAndRefresh(
                () => api.deleteCorporateEvent(event.id),
                edited,
              );
              if (!outcome.ok) setError(outcome.message);
            }}
          />
        ))}
      <p role="status" className="text-loss text-sm empty:hidden">
        {error}
      </p>

      <Modal open={creating} onClose={() => setCreating(false)} title="Novo evento">
        <EventForm onSaved={edited} />
      </Modal>
      <Modal
        open={costing !== null}
        onClose={() => setCosting(null)}
        title={
          costing
            ? `Custo da ${EVENT_LABEL[costing.kind].toLowerCase()} de ${costing.ticker}`
            : "Custo"
        }
      >
        {costing && <CostForm event={costing} hidden={hidden} onSaved={edited} />}
      </Modal>
      <Modal
        open={editing !== null}
        onClose={() => setEditing(null)}
        title={
          editing
            ? `Editar ${EVENT_LABEL[editing.kind].toLowerCase()} de ${editing.ticker}`
            : "Editar evento"
        }
      >
        {editing && <EventForm key={editing.id} event={editing} onSaved={edited} />}
      </Modal>
    </section>
  );
}

function quantityWord(kind: CorporateEventKind): string {
  if (kind === "reverse_split") return "no total";
  return kind === "amortization" ? "cotas" : "recebidas";
}

function EventList({
  events,
  limit,
  hidden,
  onMore,
  onCost,
  onEdit,
  onDelete,
}: {
  events: CorporateEventItem[];
  limit: number;
  hidden: boolean;
  onMore: () => void;
  onCost: (event: CorporateEventItem) => void;
  onEdit: (event: CorporateEventItem) => void;
  onDelete: (event: CorporateEventItem) => Promise<void>;
}) {
  const ask = useConfirm();
  // Pendentes primeiro: é o que pede ação.
  const ordered = [...events].sort((a, b) => Number(b.cost_pending) - Number(a.cost_pending));
  const pending = events.filter((e) => e.cost_pending).length;
  return (
    <>
      {pending > 0 && (
        <p className="bg-warn-bg text-warn-ink rounded-2xl p-4 text-sm font-medium">
          {count(pending, "evento")} sem custo por ação. Até informar, essas ações entram com custo
          zero e o preço médio fica menor do que o real.
        </p>
      )}
      <ul className="bg-surface divide-line divide-y overflow-hidden rounded-2xl">
        {ordered.slice(0, limit).map((event) => (
          <li key={event.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3.5">
            <span className="min-w-0 basis-full sm:flex-1">
              <span className="font-semibold">{event.ticker}</span>{" "}
              <span>{EVENT_LABEL[event.kind]}</span>
              <span className="text-muted block text-xs">
                {formatDate(event.event_date)} · {formatQuantity(event.quantity, hidden)}{" "}
                {quantityWord(event.kind)}
                {event.manual ? " · lançado à mão" : " · extrato da B3"}
              </span>
            </span>
            {event.kind === "bonus" || event.kind === "subscription" ? (
              event.cost_pending ? (
                <button
                  type="button"
                  onClick={() => onCost(event)}
                  className="bg-warn-bg text-warn-ink focus-visible:outline-brand rounded-full px-3 py-1.5 text-sm font-semibold focus-visible:outline-2"
                >
                  Informar custo
                </button>
              ) : (
                <button
                  type="button"
                  onClick={() => onCost(event)}
                  className="text-muted hover:text-ink text-sm tabular-nums underline-offset-4 hover:underline"
                >
                  {formatMoney(event.unit_cost ?? "0", event.currency, hidden)} por ação
                </button>
              )
            ) : event.kind === "amortization" ? (
              <span className="text-muted text-sm tabular-nums">
                {formatMoney(event.unit_cost ?? "0", event.currency, hidden)} por cota
              </span>
            ) : null}
            <button
              type="button"
              aria-label={`Editar ${EVENT_LABEL[event.kind].toLowerCase()} de ${event.ticker} em ${formatDate(event.event_date)}`}
              onClick={() => onEdit(event)}
              className={ROW_QUIET}
            >
              Editar
            </button>
            <button
              type="button"
              aria-label={`Excluir ${EVENT_LABEL[event.kind].toLowerCase()} de ${event.ticker} em ${formatDate(event.event_date)}`}
              onClick={() => {
                const text = `${eventDeleteQuestion(event)} ${eventDeleteNote(event)}`;
                void ask(text, { confirmLabel: "Excluir", title: "Excluir evento" }).then((yes) => {
                  if (yes) void onDelete(event);
                });
              }}
              className={ROW_QUIET}
            >
              Excluir
            </button>
          </li>
        ))}
      </ul>
      {ordered.length > limit && <ShowMore remaining={ordered.length - limit} onClick={onMore} />}
    </>
  );
}

function CostForm({
  event,
  hidden,
  onSaved,
}: {
  event: CorporateEventItem;
  hidden: boolean;
  onSaved: () => Promise<void>;
}) {
  const [cost, setCost] = useState(event.unit_cost ? event.unit_cost.replace(".", ",") : "");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function save(value: string | null) {
    setBusy(true);
    setError(null);
    try {
      await api.setEventCost(event.id, value);
      await onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não foi possível salvar.");
    } finally {
      setBusy(false);
    }
  }

  function submit(formEvent: React.FormEvent) {
    formEvent.preventDefault();
    const value = parseDecimalInput(cost, 8);
    if (value === null) {
      setError(`Custo inválido (${DECIMAL_HINT}).`);
      return;
    }
    void save(value);
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-4" noValidate>
      <p className="text-muted text-sm">
        {formatQuantity(event.quantity, hidden)} ações em {formatDate(event.event_date)}.{" "}
        {COST_HELP}
      </p>
      <label className={LABEL}>
        Custo por ação ({event.currency === "BRL" ? "R$" : "US$"})
        <PriceInput
          value={cost}
          onChange={(e) => setCost(e.target.value)}
          placeholder="18,45"
          className={FIELD}
        />
      </label>
      <p role="status" className="text-loss text-sm empty:hidden">
        {error}
      </p>
      <div className="flex flex-wrap items-center gap-3">
        <button type="submit" disabled={busy} className={PRIMARY}>
          {busy ? "Salvando…" : "Salvar custo"}
        </button>
        {!event.cost_pending && (
          <button
            type="button"
            disabled={busy}
            onClick={() => void save(null)}
            className="text-muted text-sm font-semibold underline-offset-4 hover:underline"
          >
            Voltar a pendente
          </button>
        )}
      </div>
    </form>
  );
}

/**
 * Lançar um evento à mão ou, com `event`, corrigir um salvo (manual ou do extrato: a correção
 * vale mesmo se o arquivo for importado de novo).
 */
export function EventForm({
  event = null,
  onSaved,
}: {
  event?: CorporateEventItem | null;
  onSaved: () => Promise<void>;
}) {
  const [kind, setKind] = useState<CorporateEventKind>(event?.kind ?? "split");
  const [ticker, setTicker] = useState(event?.ticker ?? "");
  const [date, setDate] = useState(event?.event_date ?? todayIso());
  const [quantity, setQuantity] = useState(event ? toField(event.quantity) : "");
  const [cost, setCost] = useState(event?.unit_cost ? toField(event.unit_cost) : "");
  const [currency, setCurrency] = useState<CurrencyCode>(event?.currency ?? "BRL");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const giveBack = kind === "amortization";
  const withCost = kind === "bonus" || kind === "subscription" || giveBack;

  async function submit(formEvent: React.FormEvent) {
    formEvent.preventDefault();
    const code = ticker.trim().toUpperCase();
    if (!code) return setError("Informe o código do ativo.");
    const amount = parseDecimalInput(quantity, 10);
    if (amount === null || /^0(\.0*)?$/.test(amount)) return setError("Quantidade inválida.");
    const unitCost = withCost && cost.trim() !== "" ? parseDecimalInput(cost, 8) : null;
    if (withCost && cost.trim() !== "" && unitCost === null)
      return setError(`${giveBack ? "Valor" : "Custo"} inválido (${DECIMAL_HINT}).`);
    if (giveBack && (unitCost === null || /^0(\.0*)?$/.test(unitCost)))
      return setError("Informe a devolução de capital por cota.");
    setBusy(true);
    setError(null);
    try {
      const input = {
        event_date: date,
        ticker: code,
        kind,
        quantity: amount,
        currency: giveBack ? "BRL" : currency,
        unit_cost: unitCost,
      };
      if (event) await api.updateCorporateEvent(event.id, input);
      else await api.createCorporateEvent(input);
      await onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não foi possível salvar.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={(e) => void submit(e)} className="flex flex-col gap-4" noValidate>
      <div className="grid gap-4 sm:grid-cols-2">
        <label className={LABEL}>
          Tipo
          <select
            value={kind}
            onChange={(e) => setKind(e.target.value as CorporateEventKind)}
            className={FIELD}
          >
            {(Object.keys(EVENT_LABEL) as CorporateEventKind[]).map((option) => (
              <option key={option} value={option}>
                {EVENT_LABEL[option]}
              </option>
            ))}
          </select>
        </label>
        <label className={LABEL}>
          Ativo
          <input
            value={ticker}
            onChange={(e) => setTicker(e.target.value)}
            placeholder="ITSA4"
            autoCapitalize="characters"
            maxLength={12}
            className={`${FIELD} uppercase`}
          />
        </label>
        <label className={LABEL}>
          {giveBack ? "Data com" : "Data"}
          <input
            type="date"
            value={date}
            onChange={(e) => setDate(e.target.value)}
            className={FIELD}
          />
        </label>
        <label className={LABEL}>
          Quantidade
          <QuantityInput
            value={quantity}
            onChange={(e) => setQuantity(e.target.value)}
            placeholder="100"
            className={FIELD}
            aria-describedby="quantidade-evento"
          />
          <span id="quantidade-evento" className="text-muted text-xs font-normal">
            {QUANTITY_HELP[kind]}
          </span>
        </label>
        {withCost && (
          <label className={LABEL}>
            {giveBack ? "Devolução de capital por cota (R$)" : "Custo por ação (opcional)"}
            <PriceInput
              value={cost}
              onChange={(e) => setCost(e.target.value)}
              placeholder="18,45"
              className={FIELD}
            />
          </label>
        )}
        {!giveBack && (
          <label className={LABEL}>
            Moeda
            <select
              value={currency}
              onChange={(e) => setCurrency(e.target.value as CurrencyCode)}
              className={FIELD}
            >
              <option value="BRL">Real (R$)</option>
              <option value="USD">Dólar (US$)</option>
            </select>
          </label>
        )}
      </div>
      {withCost && <p className="text-muted text-xs">{giveBack ? AMORTIZATION_HELP : COST_HELP}</p>}
      {event && !event.manual && <ImportedNote fileName={event.import_file_name} />}
      <p role="status" className="text-loss text-sm empty:hidden">
        {error}
      </p>
      <button type="submit" disabled={busy} className={`${PRIMARY} self-start`}>
        {busy ? "Salvando…" : event ? "Salvar alterações" : "Lançar evento"}
      </button>
    </form>
  );
}
