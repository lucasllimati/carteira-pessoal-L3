"use client";

import { useState } from "react";

import { useConfirm } from "@/components/confirm-dialog";
import { LoadError } from "@/components/load-error";
import { Modal } from "@/components/modal";
import {
  BTN_PRIMARY,
  BTN_SECONDARY,
  CARD,
  CARD_TITLE,
  NOTICE,
  ROW_ACTION,
  ROW_LINK,
  ROW_QUIET,
  SUBTITLE,
} from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import type { FinanceCategory } from "@/lib/finance";
import { formatDate, formatMoney } from "@/lib/format";
import { todayIso } from "@/lib/forms";
import { count } from "@/lib/plural";
import { chargeMessage, LATER, reasonOf, remindText } from "@/lib/receivables";

import { MatchPicker } from "./match-picker";
import { PayingCard } from "./paying-card";
import { ReceivableForm } from "./receivable-form";
import type { Run } from "./resolve-panel";

/** Quem está devendo, quanto e quando cobrar. O app só lembra: não fala com ninguém. */
export function ReceivablesTab({
  accounts,
  categories,
  hidden,
  onChanged,
}: {
  accounts: api.FinanceAccount[];
  categories: FinanceCategory[];
  hidden: boolean;
  onChanged: () => Promise<void>;
}) {
  const { state, reload } = useResource(api.getReceivables);
  if (state.kind === "loading") {
    return (
      <div role="status" className="bg-surface h-64 animate-pulse rounded-2xl">
        <span className="sr-only">Carregando o que falta receber…</span>
      </div>
    );
  }
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  return (
    <ReceivableList
      data={state.data}
      accounts={accounts}
      categories={categories}
      hidden={hidden}
      onChanged={async () => {
        await Promise.all([reload(), onChanged()]);
      }}
    />
  );
}

const keyOf = (item: api.Receivable) => item.id ?? item.expense?.id ?? "";

/** No celular abre o "compartilhar" do aparelho; no computador, copia. */
async function share(text: string): Promise<string> {
  if (navigator.share && window.matchMedia("(pointer: coarse)").matches) {
    try {
      await navigator.share({ text });
    } catch {
      // Fechou sem escolher: não é erro.
    }
    return "";
  }
  try {
    await navigator.clipboard.writeText(text);
    return "Mensagem copiada: é só colar na conversa.";
  } catch {
    return `Copie a mensagem: ${text}`;
  }
}

export function ReceivableList({
  data,
  accounts,
  categories,
  hidden,
  onChanged,
}: {
  data: api.Receivables;
  accounts: api.FinanceAccount[];
  categories: FinanceCategory[];
  hidden: boolean;
  onChanged: () => Promise<unknown>;
}) {
  const ask = useConfirm();
  const [editing, setEditing] = useState<string | null>(null);
  const [returning, setReturning] = useState<api.FinanceTransaction | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState("");
  const today = todayIso();

  const run: Run = async (action) => {
    setBusy(true);
    setError(null);
    setNotice("");
    try {
      await action();
      await onChanged();
      return true;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu certo.");
      return false;
    } finally {
      setBusy(false);
    }
  };

  const save = async (item: api.Receivable | null, body: api.ReceivableInput) => {
    const ok = await run(() =>
      item?.id
        ? api.updateReceivable(item.id, body)
        : api.createReceivable(body, item?.expense?.id ?? null),
    );
    if (ok) setEditing(null);
  };

  const remove = async (item: api.Receivable) => {
    const split = item.expense !== null;
    const sure = await ask(
      split
        ? "Só o lembrete sai. O gasto continua dividido e o valor continua a receber."
        : "O valor deixa de aparecer como dinheiro a receber.",
      { title: "Apagar este lembrete?", confirmLabel: "Apagar" },
    );
    if (sure && item.id) await run(() => api.deleteReceivable(item.id ?? ""));
  };

  const quit = async (item: api.Receivable) => {
    const value = formatMoney(item.amount, item.currency, hidden);
    const sure = await ask(
      item.expense
        ? `${value} passam a contar como gasto seu, no mês da compra. Dá para desfazer.`
        : `${value} saem da lista e os lembretes param. Dá para desfazer.`,
      { title: "Desistir de receber?", confirmLabel: "Desistir" },
    );
    if (sure) await run(() => api.giveUp(item.id ?? "", true));
  };

  const later = (item: api.Receivable, day: string) =>
    run(() =>
      api.updateReceivable(item.id ?? "", {
        who: item.who ?? "",
        note: item.note,
        amount: item.expense ? null : item.amount,
        remind_on: day,
        monthly: item.monthly,
      }),
    );

  return (
    <div className="flex flex-col gap-6">
      <PayingCard
        data={data}
        today={today}
        hidden={hidden}
        action={
          editing !== "new" && (
            <button type="button" onClick={() => setEditing("new")} className={BTN_PRIMARY}>
              Adicionar
            </button>
          )
        }
      >
        <p role="alert" className="text-loss text-sm empty:hidden">
          {error ?? ""}
        </p>
        <p role="status" className="text-sm break-words empty:hidden">
          {notice}
        </p>
        {editing === "new" && (
          <ReceivableForm
            current={null}
            fromExpense={false}
            busy={busy}
            onSave={(body) => void save(null, body)}
            onCancel={() => setEditing(null)}
          />
        )}
        {data.open.length === 0 && editing !== "new" && (
          <p className="text-muted text-sm">
            Ninguém te deve nada por aqui. Emprestou dinheiro? Adicione. Pagou uma conta dividida?
            Em Conciliar, abra o gasto e escolha “Paguei por outra pessoa”.
          </p>
        )}
        {data.open.length > 0 && (
          <ul className="divide-line divide-y">
            {data.open.map((item) => {
              const when = remindText(item.remind_on, today);
              const reason = reasonOf(item);
              const label = item.who ?? reason ?? "este valor";
              return (
                <li key={keyOf(item)} className="flex flex-col gap-3 py-4 first:pt-0 last:pb-0">
                  <div className="flex items-start justify-between gap-4">
                    <div className="min-w-0">
                      <h3 className="font-semibold break-words">
                        {item.who ?? "Falta dizer quem"}
                      </h3>
                      <p className="text-muted text-sm break-words">
                        {[
                          reason,
                          item.expense && `pago em ${formatDate(item.expense.posted_on)}`,
                          item.monthly && "todo mês",
                        ]
                          .filter(Boolean)
                          .join(" · ")}
                      </p>
                      <p
                        className={`text-sm ${when.due ? "text-warn-ink font-medium" : "text-muted"}`}
                      >
                        {when.text}
                      </p>
                    </div>
                    <p className="shrink-0 text-lg font-semibold tabular-nums">
                      {formatMoney(item.amount, item.currency, hidden)}
                    </p>
                  </div>
                  {item.payment && item.id && editing !== keyOf(item) && (
                    <div
                      className={`${NOTICE} flex flex-wrap items-center justify-between gap-3 text-sm`}
                    >
                      <p className="min-w-0 flex-1 basis-56 break-words">
                        Parece que {item.who} pagou: entrou{" "}
                        <strong className="font-semibold">
                          {formatMoney(item.payment.amount, item.payment.currency, hidden)}
                        </strong>{" "}
                        em {formatDate(item.payment.posted_on)}.
                        {item.payment.amount !== item.amount && " É uma parte do que falta."}
                      </p>
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() =>
                          void run(() => api.receiveWith(item.id ?? "", item.payment?.id ?? ""))
                        }
                        className={BTN_SECONDARY}
                      >
                        Sim, foi isso
                      </button>
                    </div>
                  )}
                  {editing === keyOf(item) ? (
                    <ReceivableForm
                      current={item}
                      fromExpense={item.expense !== null}
                      busy={busy}
                      onSave={(body) => void save(item, body)}
                      onCancel={() => setEditing(null)}
                    />
                  ) : (
                    <div className="flex flex-wrap items-center gap-2">
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() =>
                          item.expense
                            ? setReturning(item.expense)
                            : void run(() => api.markReceived(item.id ?? "", true))
                        }
                        className={ROW_ACTION}
                      >
                        Já recebi<span className="sr-only"> de {label}</span>
                      </button>
                      {item.id === null ? (
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => setEditing(keyOf(item))}
                          className={ROW_ACTION}
                        >
                          Criar lembrete<span className="sr-only"> de {label}</span>
                        </button>
                      ) : (
                        <>
                          <button
                            type="button"
                            disabled={hidden}
                            title={hidden ? "Mostre os valores para usar a mensagem" : undefined}
                            onClick={() => void share(chargeMessage(item)).then(setNotice)}
                            className={ROW_ACTION}
                          >
                            Mensagem pronta<span className="sr-only"> para {label}</span>
                          </button>
                          <select
                            aria-label={`Lembrar de novo de ${label}`}
                            value=""
                            disabled={busy}
                            onChange={(e) =>
                              void later(item, LATER[Number(e.target.value)].from(today))
                            }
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
                          {!hidden && (
                            <button
                              type="button"
                              disabled={busy}
                              onClick={() => setEditing(keyOf(item))}
                              className={ROW_LINK}
                            >
                              Editar<span className="sr-only"> {label}</span>
                            </button>
                          )}
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => void quit(item)}
                            className={ROW_QUIET}
                          >
                            Desistir<span className="sr-only"> de receber de {label}</span>
                          </button>
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => void remove(item)}
                            className={ROW_QUIET}
                          >
                            Apagar<span className="sr-only"> o lembrete de {label}</span>
                          </button>
                        </>
                      )}
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </PayingCard>

      {data.received.length > 0 && (
        <section aria-labelledby="ja-recebidos" className={CARD}>
          <div>
            <h2 id="ja-recebidos" className={CARD_TITLE}>
              Já recebidos
            </h2>
            <p className={SUBTITLE}>
              Se o dinheiro caiu na conta, em Conciliar responda “Já era meu”: assim ele não conta
              como renda.
            </p>
          </div>
          <ul className="divide-line divide-y text-sm">
            {data.received.map((item) => (
              <li key={keyOf(item)} className="flex items-center justify-between gap-3 py-2.5">
                <span className="min-w-0 break-words">
                  <strong className="font-medium">{item.who}</strong>
                  <span className="text-muted">
                    {" "}
                    · {formatMoney(item.amount, item.currency, hidden)} em{" "}
                    {formatDate(item.settled_on ?? today)}
                  </span>
                </span>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void run(() => api.markReceived(item.id ?? "", false))}
                  className={ROW_ACTION}
                >
                  Desfazer<span className="sr-only"> o recebido de {item.who}</span>
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}

      {data.given_up.length > 0 && (
        <section aria-labelledby="desistiu" className={CARD}>
          <h2 id="desistiu" className={CARD_TITLE}>
            Você desistiu de receber neste ano
          </h2>
          <ul className="divide-line divide-y text-sm">
            {data.given_up.map((item) => (
              <li key={keyOf(item)} className="flex items-center justify-between gap-3 py-2.5">
                <span className="min-w-0 break-words">
                  <strong className="font-medium">{item.who}</strong>
                  <span className="text-muted">
                    , {formatMoney(item.amount, item.currency, hidden)} em{" "}
                    {formatDate(item.given_up_on ?? today)}
                  </span>
                </span>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void run(() => api.giveUp(item.id ?? "", false))}
                  className={ROW_ACTION}
                >
                  Desfazer<span className="sr-only"> a desistência de {item.who}</span>
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}

      {data.open.some((i) => i.id === null) && (
        <p className="text-muted text-sm">
          {count(
            data.open.filter((i) => i.id === null).length,
            "gasto dividido ainda está",
            "gastos divididos ainda estão",
          )}{" "}
          sem lembrete.
        </p>
      )}

      <Modal
        open={returning !== null}
        onClose={() => setReturning(null)}
        title="Qual entrada devolveu este gasto?"
      >
        {returning && (
          <>
            <MatchPicker
              item={returning}
              accounts={accounts}
              categories={categories}
              hidden={hidden}
              busy={busy}
              onAnswer={async (action) => {
                const ok = await run(action);
                if (ok) setReturning(null);
                return ok;
              }}
            />
            <p role="alert" className="text-loss text-sm empty:hidden">
              {error ?? ""}
            </p>
          </>
        )}
      </Modal>
    </div>
  );
}
