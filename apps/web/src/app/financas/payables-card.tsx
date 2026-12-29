"use client";

import { useState } from "react";

import { useConfirm } from "@/components/confirm-dialog";
import { LoadError } from "@/components/load-error";
import { Modal } from "@/components/modal";
import { MoneyInput } from "@/components/number-input";
import { RevealGate } from "@/components/reveal-gate";
import {
  BTN_PRIMARY,
  BTN_SECONDARY,
  CARD,
  CARD_TITLE,
  FIELD,
  LABEL,
  ROW_ACTION,
  ROW_LINK,
  ROW_QUIET,
  SUBTITLE,
} from "@/components/ui";
import { useResource } from "@/components/use-resource";
import { addDays } from "@/lib/agenda";
import * as api from "@/lib/api";
import { sumMoney } from "@/lib/decimal";
import { entryOf } from "@/lib/entry-name";
import { formatDate, formatMoney } from "@/lib/format";
import { DECIMAL_HINT, parseDecimalInput, todayIso } from "@/lib/forms";
import { whenFree } from "@/lib/when-free";

import { EntryPicker } from "./entry-picker";

/** "Você deve": o que alguém comprou para a pessoa e ela ainda vai devolver. */
export function PayablesCard({
  accounts,
  hidden,
  onChanged,
}: {
  accounts: api.FinanceAccount[];
  hidden: boolean;
  onChanged: () => Promise<void>;
}) {
  const { state, reload } = useResource(load);
  if (state.kind === "loading")
    return (
      <div role="status" className="bg-surface h-40 animate-pulse rounded-2xl">
        <span className="sr-only">Carregando o que você deve…</span>
      </div>
    );
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  return (
    <PayableList
      data={state.data}
      accounts={accounts}
      hidden={hidden}
      onChanged={async () => {
        await Promise.all([reload(), onChanged()]);
      }}
    />
  );
}

const load = () => whenFree(api.getPayables);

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
  const [paying, setPaying] = useState<api.Payable | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const today = todayIso();
  const total = sumMoney(data.open.map((item) => item.amount));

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
    } finally {
      setBusy(false);
    }
  }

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
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <h2 id="voce-deve" className={CARD_TITLE}>
            Você deve
          </h2>
          <p className={SUBTITLE}>
            Alguém comprou para você? Anote aqui e, quando pagar, ligue ao Pix. O gasto conta uma
            vez só, no pagamento.
          </p>
        </div>
        {data.open.length > 0 && (
          <p className="text-xl font-semibold tabular-nums">{formatMoney(total, "BRL", hidden)}</p>
        )}
      </div>
      <p role="alert" className="text-loss text-sm empty:hidden">
        {paying === null ? (error ?? "") : ""}
      </p>
      {editing === "new" ? (
        form(null)
      ) : (
        <button
          type="button"
          onClick={() => setEditing("new")}
          className={`${BTN_SECONDARY} self-start`}
        >
          Anotar o que devo
        </button>
      )}
      {data.open.length > 0 && (
        <ul aria-label="A pagar" className="divide-line divide-y">
          {data.open.map((item) => (
            <li key={item.id} className="flex flex-col gap-3 py-4 first:pt-0 last:pb-0">
              <div className="flex items-start justify-between gap-4">
                <div className="min-w-0">
                  <h3 className="font-semibold break-words">{item.who}</h3>
                  <p className="text-muted text-sm break-words">
                    {[item.note, item.bought_on && `comprado em ${formatDate(item.bought_on)}`]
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
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => setPaying(item)}
                    className={ROW_ACTION}
                  >
                    Já paguei<span className="sr-only"> {item.who}</span>
                  </button>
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
                      : ", sem lançamento ligado"}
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
              Escolha o Pix que você mandou. Se for menos que o total, o resto continua a pagar.
            </p>
            <p role="alert" className="text-loss text-sm empty:hidden">
              {error ?? ""}
            </p>
            <EntryPicker
              accounts={accounts}
              side="payment"
              amount={paying.amount}
              near={paying.remind_on ?? today}
              hidden={hidden}
              busy={busy}
              onPick={(entry) => void run(() => api.payPayable(paying.id, entry.id))}
            />
            <button
              type="button"
              disabled={busy}
              onClick={() => void run(() => api.payPayable(paying.id, null))}
              className={BTN_SECONDARY}
            >
              Paguei em dinheiro ou fora do app
            </button>
          </div>
        )}
      </Modal>
    </section>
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
