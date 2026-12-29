"use client";

import { useState } from "react";

import { useConfirm } from "@/components/confirm-dialog";
import { Modal } from "@/components/modal";
import { MoneyInput } from "@/components/number-input";
import { RevealGate } from "@/components/reveal-gate";
import {
  BTN_PRIMARY,
  BTN_SECONDARY,
  CARD,
  CARD_TITLE,
  FIELD,
  KPI_1,
  KPI_3,
  KPI_LABEL,
  LABEL,
  ROW_ACTION,
  ROW_LINK,
  ROW_QUIET,
  SUBTITLE,
} from "@/components/ui";
import { addDays } from "@/lib/agenda";
import * as api from "@/lib/api";
import { sumMoney } from "@/lib/decimal";
import { entryOf } from "@/lib/entry-name";
import { formatDate, formatMoney } from "@/lib/format";
import { DECIMAL_HINT, parseDecimalInput, todayIso } from "@/lib/forms";
import { coveredBy, methodLabel, METHODS, payableInput, samePerson } from "@/lib/payables";
import { byPerson, waitText } from "@/lib/receivables";

import { EntryPicker } from "./entry-picker";
import { PeopleBars } from "./people-bars";
import { LaterSelect } from "./reminders-tab";

/** "Você deve": o que alguém comprou para a pessoa e ela ainda vai devolver, por pessoa. */
export function PayableList({
  data,
  accounts,
  hidden,
  onChanged,
}: {
  data: api.Payables;
  accounts: api.FinanceAccount[];
  hidden: boolean;
  onChanged: () => Promise<void>;
}) {
  const ask = useConfirm();
  const [editing, setEditing] = useState<string | null>(null);
  const [paying, setPaying] = useState<api.Payable[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const today = todayIso();
  const total = sumMoney(data.open.map((item) => item.amount));
  const people = byPerson(data.open.map((item) => ({ ...item, currency: "BRL" as const })));
  const oldest = data.open
    .flatMap((item) => item.bought_on ?? [])
    .sort()
    .at(0);
  const next = data.open
    .flatMap((item) => item.remind_on ?? [])
    .sort()
    .at(0);
  const [method, setMethod] = useState<api.PayMethod>("cash");

  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await action();
      await onChanged();
      setEditing(null);
      setPaying(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu certo.");
      // Um pagamento de várias pode ter parado no meio: a lista mostra o que já valeu.
      await onChanged();
    } finally {
      setBusy(false);
    }
  }

  const payTotal = sumMoney((paying ?? []).map((item) => item.amount));
  const startPaying = (items: api.Payable[]) => {
    setError(null);
    setMethod(items[0].method && items[0].method !== "pix" ? items[0].method : "cash");
    setPaying(items);
  };

  const form = (current: api.Payable | null) => (
    <PayableForm
      current={current}
      busy={busy}
      onSave={(body) =>
        void run(() => (current ? api.updatePayable(current.id, body) : api.createPayable(body)))
      }
      onCancel={() => setEditing(null)}
    />
  );

  return (
    <section aria-labelledby="voce-deve" className={CARD}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1 basis-64">
          <h2 id="voce-deve" className={CARD_TITLE}>
            Você deve
          </h2>
          {data.open.length > 0 && (
            <p className={`${KPI_1} mt-1`}>{formatMoney(total, "BRL", hidden)}</p>
          )}
          <p className={SUBTITLE}>
            {data.open.length > 0
              ? "É o que alguém pagou por você. O gasto conta uma vez só, quando você pagar."
              : "Alguém comprou para você? Anote aqui e, quando pagar, ligue ao Pix. O lembrete aparece aqui, na Agenda e no celular, se você ligou os avisos."}
          </p>
        </div>
        {editing !== "new" && (
          <button type="button" onClick={() => setEditing("new")} className={BTN_SECONDARY}>
            Anotar o que devo
          </button>
        )}
      </div>
      {(oldest || next) && (
        <dl className="grid grid-cols-2 gap-4 sm:grid-cols-3">
          {oldest && (
            <div>
              <dt className={KPI_LABEL}>Devendo há</dt>
              <dd className={KPI_3}>{waitText(oldest, today)}</dd>
              <dd className="text-muted text-xs">desde {formatDate(oldest)}</dd>
            </div>
          )}
          {next && (
            <div>
              <dt className={KPI_LABEL}>Próximo a pagar</dt>
              <dd className={KPI_3}>{next <= today ? "Agora" : formatDate(next)}</dd>
            </div>
          )}
        </dl>
      )}
      {people.length > 0 && data.open.length > 1 && (
        <PeopleBars
          hidden={hidden}
          people={people.map(({ who, brl }) => {
            const own = data.open.filter((item) => samePerson(item.who, who));
            return {
              who,
              brl,
              text: formatMoney(brl, "BRL", hidden),
              action: own.length > 1 && (
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => startPaying(own)}
                  className={ROW_LINK}
                >
                  Pagar tudo<span className="sr-only"> de {who}</span>
                </button>
              ),
            };
          })}
        />
      )}
      <p role="alert" className="text-loss text-sm empty:hidden">
        {paying === null ? (error ?? "") : ""}
      </p>
      {editing === "new" && form(null)}
      {data.open.length > 0 && (
        <ul aria-label="A pagar" className="divide-line divide-y">
          {data.open.map((item) => (
            <li key={item.id} className="flex flex-col gap-3 py-4 first:pt-0 last:pb-0">
              <div className="flex items-start justify-between gap-4">
                <div className="min-w-0">
                  <h3 className="font-semibold break-words">{item.who}</h3>
                  <p className="text-muted text-sm break-words">
                    {[
                      item.note,
                      item.bought_on && `comprado em ${formatDate(item.bought_on)}`,
                      item.method && `pagar com ${methodLabel(item.method)}`,
                    ]
                      .filter(Boolean)
                      .join(" · ")}
                  </p>
                  {item.remind_on && (
                    <p
                      className={`text-sm ${item.remind_on <= today ? "text-warn-ink font-medium" : "text-muted"}`}
                    >
                      {item.remind_on < today
                        ? `Era para pagar em ${formatDate(item.remind_on)}`
                        : item.remind_on === today
                          ? "Pagar hoje"
                          : `Lembrar em ${formatDate(item.remind_on)}`}
                    </p>
                  )}
                </div>
                <p className="shrink-0 text-lg font-semibold tabular-nums">
                  {formatMoney(item.amount, "BRL", hidden)}
                </p>
              </div>
              {editing === item.id ? (
                <RevealGate hidden={hidden}>{form(item)}</RevealGate>
              ) : (
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => startPaying([item])}
                    className={ROW_ACTION}
                  >
                    Já paguei<span className="sr-only"> {item.who}</span>
                  </button>
                  <LaterSelect
                    label={`Lembrar de novo de pagar ${item.who}`}
                    busy={busy}
                    onPick={(day) =>
                      void run(() =>
                        api.updatePayable(item.id, payableInput(item, { remind_on: day })),
                      )
                    }
                  />
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => setEditing(item.id)}
                    className={ROW_LINK}
                  >
                    Editar<span className="sr-only"> o que devo a {item.who}</span>
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() =>
                      void (async () => {
                        const sure = await ask("Ela sai da lista. Nenhum lançamento muda.", {
                          title: "Apagar esta dívida?",
                          confirmLabel: "Apagar",
                        });
                        if (sure) await run(() => api.deletePayable(item.id));
                      })()
                    }
                    className={ROW_QUIET}
                  >
                    Apagar<span className="sr-only"> o que devo a {item.who}</span>
                  </button>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
      {data.paid.length > 0 && (
        <details className="border-line border-t pt-2">
          <summary className="focus-visible:outline-brand min-h-11 cursor-pointer py-2 text-sm font-semibold focus-visible:outline-2">
            Já pagos
          </summary>
          <ul className="divide-line divide-y text-sm">
            {data.paid.map((item) => (
              <li key={item.id} className="flex items-center justify-between gap-3 py-2.5">
                <span className="min-w-0 break-words">
                  <strong className="font-medium">{item.who}</strong>
                  <span className="text-muted">
                    {item.note && ` · ${item.note}`} · {formatMoney(item.amount, "BRL", hidden)} em{" "}
                    {formatDate(item.paid_on ?? today)}
                    {item.payment
                      ? `, por ${entryOf(item.payment).name}`
                      : `, sem lançamento ligado${item.method ? ` (${methodLabel(item.method)})` : ""}`}
                  </span>
                </span>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void run(() => api.reopenPayable(item.id))}
                  className={ROW_ACTION}
                >
                  Desfazer<span className="sr-only"> o pago a {item.who}</span>
                </button>
              </li>
            ))}
          </ul>
        </details>
      )}
      <Modal open={paying !== null} onClose={() => setPaying(null)} title="Como você pagou?">
        {paying && (
          <div className="flex flex-col gap-4">
            <p className="text-muted text-sm">
              {paying[0].who}: {formatMoney(payTotal, "BRL", hidden)}
              {paying.length > 1 && ` em ${paying.length} anotações`}. Escolha o Pix que você
              mandou. Se for menos que isso, o resto continua a pagar.
            </p>
            <p role="alert" className="text-loss text-sm empty:hidden">
              {error ?? ""}
            </p>
            <EntryPicker
              accounts={accounts}
              side="payment"
              amount={payTotal}
              near={paying[0].remind_on ?? today}
              hidden={hidden}
              busy={busy}
              onPick={(entry) =>
                void run(async () => {
                  for (const item of coveredBy(paying, entry.amount))
                    await api.payPayable(item.id, entry.id);
                })
              }
            />
            <div className="border-line flex flex-wrap items-end gap-3 border-t pt-4">
              <label className={LABEL}>
                Não está nos lançamentos? Diga como pagou
                <MethodSelect value={method} onChange={(value) => value && setMethod(value)} />
              </label>
              <button
                type="button"
                disabled={busy}
                onClick={() =>
                  void run(async () => {
                    for (const item of paying) await api.payPayable(item.id, null, method);
                  })
                }
                className={BTN_SECONDARY}
              >
                Marcar como pago
              </button>
            </div>
          </div>
        )}
      </Modal>
    </section>
  );
}

function MethodSelect({
  value,
  empty,
  onChange,
}: {
  value: api.PayMethod | null;
  /** O texto de "ainda não sei"; sem ele, precisa escolher. */
  empty?: string;
  onChange: (value: api.PayMethod | null) => void;
}) {
  return (
    <select
      value={value ?? ""}
      onChange={(e) => onChange((e.target.value || null) as api.PayMethod | null)}
      className={FIELD}
    >
      {empty && <option value="">{empty}</option>}
      {METHODS.map((m) => (
        <option key={m.value} value={m.value}>
          {m.label}
        </option>
      ))}
    </select>
  );
}

function PayableForm({
  current,
  busy,
  onSave,
  onCancel,
}: {
  current: api.Payable | null;
  busy: boolean;
  onSave: (body: api.PayableInput) => void;
  onCancel: () => void;
}) {
  const [who, setWho] = useState(current?.who ?? "");
  const [amount, setAmount] = useState(current?.amount.replace(".", ",") ?? "");
  const [note, setNote] = useState(current?.note ?? "");
  const [bought, setBought] = useState(current?.bought_on ?? todayIso());
  const [remind, setRemind] = useState(
    current ? (current.remind_on ?? "") : addDays(todayIso(), 7),
  );
  const [method, setMethod] = useState<api.PayMethod | null>(current ? current.method : "pix");
  const [error, setError] = useState<string | null>(null);

  function submit(event: React.FormEvent) {
    event.preventDefault();
    const value = parseDecimalInput(amount, 2);
    if (!who.trim()) return setError("Diga a quem você deve.");
    if (value === null || value.startsWith("-") || /^0(\.0*)?$/.test(value))
      return setError(`Informe quanto você deve (${DECIMAL_HINT}).`);
    setError(null);
    onSave({
      who: who.trim(),
      note: note.trim() || null,
      amount: value,
      bought_on: bought || null,
      remind_on: remind || null,
      method,
    });
  }

  return (
    <form noValidate onSubmit={submit} className="bg-mist flex flex-col gap-4 rounded-xl p-4">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <label className={LABEL}>
          A quem você deve
          <input
            value={who}
            maxLength={60}
            onChange={(e) => setWho(e.target.value)}
            placeholder="Meu irmão"
            className={FIELD}
          />
        </label>
        <label className={LABEL}>
          Quanto (R$)
          <MoneyInput
            value={amount}
            onChange={(e) => setAmount(e.target.value)}
            placeholder="11,99"
            className={FIELD}
          />
        </label>
        <label className={LABEL}>
          O que a pessoa comprou
          <input
            value={note}
            maxLength={120}
            onChange={(e) => setNote(e.target.value)}
            placeholder="Batata"
            className={FIELD}
          />
        </label>
        <label className={LABEL}>
          Dia da compra (opcional)
          <input
            type="date"
            value={bought}
            onChange={(e) => setBought(e.target.value)}
            className={FIELD}
          />
        </label>
        <label className={LABEL}>
          Lembrar de pagar em (opcional)
          <input
            type="date"
            value={remind}
            onChange={(e) => setRemind(e.target.value)}
            className={FIELD}
          />
        </label>
        <label className={LABEL}>
          Como vai pagar (opcional)
          <MethodSelect value={method} empty="Ainda não sei" onChange={setMethod} />
        </label>
      </div>
      <p role="alert" className="text-loss text-sm empty:hidden">
        {error ?? ""}
      </p>
      <div className="flex flex-wrap gap-3">
        <button type="submit" disabled={busy} className={BTN_PRIMARY}>
          {busy ? "Salvando…" : "Salvar"}
        </button>
        <button type="button" onClick={onCancel} className={BTN_SECONDARY}>
          Cancelar
        </button>
      </div>
    </form>
  );
}
