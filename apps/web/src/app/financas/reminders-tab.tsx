"use client";

import { useState } from "react";

import { LoadError } from "@/components/load-error";
import { Modal } from "@/components/modal";
import { RevealGate } from "@/components/reveal-gate";
import { CARD, CARD_TITLE, ROW_ACTION, ROW_LINK } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { entryOf } from "@/lib/entry-name";
import { isDue, reminderGroups } from "@/lib/entry-reminders";
import type { FinanceCategory } from "@/lib/finance";
import { formatDate } from "@/lib/format";
import { todayIso } from "@/lib/forms";
import { LATER } from "@/lib/receivables";

import { EntriesSwitch, type EntriesView } from "./entries-switch";
import { EntryEditor } from "./entry-editor";
import { SignedMoney } from "./signed-money";

/** Os lançamentos que a pessoa quer rever, de qualquer mês, até ela dizer que resolveu. */
export function RemindersTab({
  accounts,
  categories,
  hidden,
  onView,
  onChanged,
}: {
  accounts: api.FinanceAccount[];
  categories: FinanceCategory[];
  hidden: boolean;
  onView: (view: EntriesView) => void;
  onChanged: () => Promise<void>;
}) {
  const { state, reload } = useResource(api.getReminders);
  const [open, setOpen] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<{ ok: boolean; text: string } | null>(null);

  async function run(action: () => Promise<unknown>, text: string) {
    setBusy(true);
    setNotice(null);
    try {
      await action();
      await reload();
      setNotice({ ok: true, text });
    } catch (err) {
      setNotice({ ok: false, text: err instanceof Error ? err.message : "Não deu certo." });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <EntriesSwitch view="reminders" onView={onView} />
      <p
        role={notice?.ok === false ? "alert" : "status"}
        className={`text-sm empty:hidden ${notice?.ok === false ? "text-loss" : "text-gain"}`}
      >
        {notice?.text ?? ""}
      </p>
      {state.kind === "loading" && (
        <div role="status" className="bg-surface h-48 animate-pulse rounded-2xl">
          <span className="sr-only">Carregando os lembretes…</span>
        </div>
      )}
      {state.kind === "error" && <LoadError message={state.message} onRetry={reload} />}
      {state.kind === "ready" && (
        <ReminderList
          items={state.data}
          accounts={accounts}
          hidden={hidden}
          busy={busy}
          onOpen={setOpen}
          onDone={(item) =>
            void run(() => api.clearReminder(item.id), `${entryOf(item).name}: resolvido.`)
          }
          onLater={(item, day) =>
            void run(
              () => api.setReminder(item.id, item.reminder ?? "", day),
              `Lembrar de novo em ${formatDate(day)}.`,
            )
          }
        />
      )}
      <Modal open={open !== null} onClose={() => setOpen(null)} title="Lançamento" large>
        {open !== null && (
          <RevealGate hidden={hidden}>
            <EntryEditor
              id={open}
              accounts={accounts}
              categories={categories}
              onChanged={async () => {
                await Promise.all([reload(), onChanged()]);
              }}
              onClose={() => setOpen(null)}
            />
          </RevealGate>
        )}
      </Modal>
    </div>
  );
}

export function ReminderList({
  items,
  accounts,
  hidden,
  busy,
  onOpen,
  onDone,
  onLater,
}: {
  items: api.FinanceTransaction[];
  accounts: api.FinanceAccount[];
  hidden: boolean;
  busy: boolean;
  onOpen: (id: string) => void;
  onDone: (item: api.FinanceTransaction) => void;
  onLater: (item: api.FinanceTransaction, day: string) => void;
}) {
  const today = todayIso();
  if (items.length === 0)
    return (
      <p className="text-muted text-sm">
        Nenhum lembrete. Quer dividir, decidir ou acompanhar um lançamento depois? Abra-o e escreva
        em “Lembrete e pessoas”.
      </p>
    );
  return reminderGroups(items, today).map((group) => (
    <section key={group.title} aria-label={group.title} className={CARD}>
      <h2 className={CARD_TITLE}>{group.title}</h2>
      <ul className="divide-line divide-y">
        {group.items.map((item) => {
          const { name } = entryOf(item);
          return (
            <li
              key={item.id}
              className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 py-3 first:pt-0 last:pb-0"
            >
              <div className="min-w-0 flex-1 basis-56">
                <p className="font-semibold break-words">{item.reminder}</p>
                <p className="text-sm break-words">
                  {name} · <SignedMoney item={item} hidden={hidden} />
                </p>
                <p className="text-muted text-sm break-words">
                  {[
                    formatDate(item.posted_on),
                    accounts.find((a) => a.id === item.account_id)?.name,
                    item.related.length > 0 && `com ${item.related.join(", ")}`,
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                </p>
                {item.reminder_on && (
                  <p
                    className={`text-sm ${isDue(item, today) ? "text-warn-ink font-medium" : "text-muted"}`}
                  >
                    {item.reminder_on === today
                      ? "Rever hoje"
                      : item.reminder_on < today
                        ? `Era para rever em ${formatDate(item.reminder_on)}`
                        : `Rever em ${formatDate(item.reminder_on)}`}
                  </p>
                )}
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => onDone(item)}
                  className={ROW_ACTION}
                >
                  Resolvido<span className="sr-only">: {name}</span>
                </button>
                <LaterSelect
                  label={`Lembrar de novo de ${name}`}
                  busy={busy}
                  onPick={(day) => onLater(item, day)}
                />
                <button type="button" onClick={() => onOpen(item.id)} className={ROW_LINK}>
                  Abrir<span className="sr-only"> ({name})</span>
                </button>
              </div>
            </li>
          );
        })}
      </ul>
    </section>
  ));
}

/** "Lembrar de novo": daqui a uns dias, sempre a partir de hoje. */
export function LaterSelect({
  label,
  busy,
  onPick,
}: {
  label: string;
  busy: boolean;
  onPick: (day: string) => void;
}) {
  return (
    <select
      aria-label={label}
      value=""
      disabled={busy}
      onChange={(e) => onPick(LATER[Number(e.target.value)].from(todayIso()))}
      className="border-line bg-surface focus-visible:outline-brand min-h-11 rounded-full border px-3 text-xs font-semibold focus-visible:outline-2 sm:min-h-8"
    >
      <option value="" disabled>
        Lembrar de novo
      </option>
      {LATER.map((option, index) => (
        <option key={option.label} value={index}>
          {option.label}
        </option>
      ))}
    </select>
  );
}
