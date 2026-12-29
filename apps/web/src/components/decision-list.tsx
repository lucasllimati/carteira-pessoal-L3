"use client";

import Link from "next/link";
import { useState } from "react";

import { useConfirm } from "@/components/confirm-dialog";
import { Segmented } from "@/components/segmented";
import { BTN_LINK, BTN_PRIMARY, BTN_SECONDARY, FIELD, LABEL, ROW_ACTION } from "@/components/ui";
import * as api from "@/lib/api";
import { ACTION_LABEL, ACTION_VERB, VERDICT_LABEL } from "@/lib/decisions";
import { formatDate } from "@/lib/format";
import { todayIso } from "@/lib/forms";

type Run = (action: () => Promise<unknown>) => Promise<void>;

/** As decisões, cada uma com o que falta: decidir no fim da espera ou rever como se saiu. */
export function DecisionList({
  items,
  showTicker,
  busy,
  run,
}: {
  items: readonly api.PurchaseReason[];
  showTicker: boolean;
  busy: boolean;
  run: Run;
}) {
  return (
    <ul className="divide-line divide-y">
      {items.map((item) => (
        <DecisionRow key={item.id} item={item} showTicker={showTicker} busy={busy} run={run} />
      ))}
    </ul>
  );
}

function when(item: api.PurchaseReason): string {
  if (item.state === "waiting") return `${ACTION_LABEL[item.action]} em espera`;
  if (item.state === "dropped")
    return `Desistiu de ${ACTION_VERB[item.action]} em ${formatDate(item.bought_on)}`;
  if (item.action === "hold") return `Decidiu manter em ${formatDate(item.bought_on)}`;
  return `${ACTION_LABEL[item.action]} de ${formatDate(item.bought_on)}`;
}

function DecisionRow({
  item,
  showTicker,
  busy,
  run,
}: {
  item: api.PurchaseReason;
  showTicker: boolean;
  busy: boolean;
  run: Run;
}) {
  const ask = useConfirm();
  const [reviewing, setReviewing] = useState(false);
  const today = todayIso();
  const waiting = item.state === "waiting";
  const due = item.reread_on <= today;
  const which = (
    <span className="sr-only">
      {" "}
      ({item.ticker}: {when(item)})
    </span>
  );
  const status = waiting
    ? due
      ? "A espera acabou: ainda quer?"
      : `Espere até ${formatDate(item.wait_until ?? item.reread_on)}`
    : due
      ? "Hora de reler: ainda vale?"
      : `Reler em ${formatDate(item.reread_on)}`;

  async function remove() {
    const sure = await ask("O texto é apagado de vez. As compras e vendas continuam.", {
      title: "Apagar esta decisão?",
      confirmLabel: "Apagar",
    });
    if (sure) await run(() => api.deletePurchaseReason(item.id));
  }

  return (
    <li className="flex flex-col gap-2 py-4 text-sm first:pt-0 last:pb-0">
      <p className="text-muted">
        {showTicker && (
          <Link
            href={`/ativo?codigo=${encodeURIComponent(item.ticker)}`}
            className={`${BTN_LINK} mr-2`}
          >
            {item.ticker}
          </Link>
        )}
        {when(item)}
      </p>
      <p className="break-words whitespace-pre-line">{item.reason}</p>
      {item.exit_rule && (
        <p className="break-words whitespace-pre-line">
          <span className="text-muted">Venderia se:</span> {item.exit_rule}
        </p>
      )}
      {item.verdict && (
        <p className="break-words whitespace-pre-line">
          <strong className="font-semibold">{VERDICT_LABEL[item.verdict]}</strong>
          <span className="text-muted">
            {item.reviewed_on ? ` · revista em ${formatDate(item.reviewed_on)}` : ""}
          </span>
          {item.lesson && <span className="block">{item.lesson}</span>}
        </p>
      )}
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
        <span className={due ? "text-warn-ink font-medium" : "text-muted"}>{status}</span>
        {waiting ? (
          <>
            <button
              type="button"
              disabled={busy}
              onClick={() => void run(() => api.decideReason(item.id, true))}
              className={ROW_ACTION}
            >
              {due ? "Fiz" : "Fiz antes do prazo"}
              {which}
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => void run(() => api.decideReason(item.id, false))}
              className={ROW_ACTION}
            >
              Desisti
              {which}
            </button>
          </>
        ) : (
          <>
            {due && (
              <button
                type="button"
                disabled={busy}
                onClick={() => void run(() => api.markReasonReread(item.id))}
                className={ROW_ACTION}
              >
                Já reli
                {which}
              </button>
            )}
            <button
              type="button"
              aria-expanded={reviewing}
              onClick={() => setReviewing(!reviewing)}
              className={ROW_ACTION}
            >
              {item.verdict ? "Rever de novo" : "Como se saiu?"}
              {which}
            </button>
          </>
        )}
        <button type="button" disabled={busy} onClick={() => void remove()} className={ROW_ACTION}>
          Apagar
          {which}
        </button>
      </div>
      {reviewing && (
        <ReviewForm
          item={item}
          busy={busy}
          onCancel={() => setReviewing(false)}
          onSave={async (verdict, lesson) => {
            await run(() => api.reviewReason(item.id, verdict, lesson));
            setReviewing(false);
          }}
        />
      )}
    </li>
  );
}

function ReviewForm({
  item,
  busy,
  onSave,
  onCancel,
}: {
  item: api.PurchaseReason;
  busy: boolean;
  onSave: (verdict: api.Verdict, lesson: string | null) => Promise<void>;
  onCancel: () => void;
}) {
  const [verdict, setVerdict] = useState<api.Verdict>(item.verdict ?? "right");
  const [lesson, setLesson] = useState(item.lesson ?? "");
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        void onSave(verdict, lesson.trim() || null);
      }}
      className="bg-mist flex flex-col gap-3 rounded-xl p-4"
    >
      <p className="text-muted">
        Julgue a decisão pelo que você sabia no dia, não pelo preço de hoje: decisão boa também pode
        dar errado.
      </p>
      <Segmented
        label="Como foi a decisão"
        value={verdict}
        onChange={setVerdict}
        options={(["right", "partly", "wrong"] as const).map((value) => ({
          value,
          label: VERDICT_LABEL[value],
        }))}
      />
      <label className={LABEL}>
        O que aprendi (opcional)
        <textarea
          rows={2}
          maxLength={500}
          value={lesson}
          onChange={(event) => setLesson(event.target.value)}
          className={`${FIELD} min-h-16 resize-y`}
        />
      </label>
      <div className="flex flex-wrap gap-3">
        <button type="submit" disabled={busy} className={BTN_PRIMARY}>
          Salvar revisão
        </button>
        <button type="button" onClick={onCancel} className={BTN_SECONDARY}>
          Cancelar
        </button>
      </div>
    </form>
  );
}
