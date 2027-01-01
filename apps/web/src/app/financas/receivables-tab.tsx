"use client";

import Link from "next/link";
import { useState } from "react";

import { useConfirm } from "@/components/confirm-dialog";
import { LoadError } from "@/components/load-error";
import { Modal } from "@/components/modal";
import { RevealGate } from "@/components/reveal-gate";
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
import { whenFree } from "@/lib/when-free";
import { placeOf } from "@/lib/card-invoice";
import { entryOf } from "@/lib/entry-name";
import { balanceOf } from "@/lib/payables";
import { leftOf } from "@/lib/reconcile";
import { horizon } from "@/lib/receivables-forecast";
import { chargeMessage, dueText, inputOf, reasonOf, remindText } from "@/lib/receivables";

import { EntryEditor } from "./entry-editor";
import { EntryPicker } from "./entry-picker";
import { CardDebts } from "./card-debt";
import { DebtsBalance } from "./debts-balance";
import { PayableList } from "./payables-card";
import { PayingCard } from "./paying-card";
import { ReceivablesForecastCard } from "./receivables-forecast-card";
import { RemindMany } from "./remind-many";
import { ReceivableForm } from "./receivable-form";
import { LaterSelect } from "./reminders-tab";
import type { Run } from "./run";
import { SplitRules } from "./split-rules";
import { SettlePanel, type SettleSource } from "./settle-panel";

/** Acima de qualquer valor: a entrada do acerto pode ser maior que cada item. */
const ANY_AMOUNT = "9999999999999.99";

const loadBoth = async () => {
  const receivables = await whenFree(api.getReceivables);
  const payables = await whenFree(api.getPayables);
  const days = horizon(receivables.open, todayIso());
  // A previsão é um extra: se ela falhar, a lista continua.
  const ahead = receivables.open.some((item) => item.remind_on)
    ? await whenFree(() => api.getCashAhead(days)).catch((error: unknown) => {
        if (error instanceof api.UnauthorizedError) throw error;
        return null;
      })
    : null;
  return { receivables, payables, ahead };
};

/** Os dois lados: quem te deve e a quem você deve, quanto e quando lembrar. O app só lembra: não fala com ninguém. */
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
  const { state, reload } = useResource(loadBoth);
  if (state.kind === "loading") {
    return (
      <div role="status" className="bg-surface h-[85svh] animate-pulse rounded-2xl">
        <span className="sr-only">Carregando o que falta receber…</span>
      </div>
    );
  }
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  const { receivables, payables, ahead } = state.data;
  const changed = async () => {
    await Promise.all([reload(), onChanged()]);
  };
  return (
    <div className="flex flex-col gap-6">
      {payables.open.length > 0 && receivables.open.length > 0 && (
        <DebtsBalance balance={balanceOf(receivables.open, payables.open)} hidden={hidden} />
      )}
      <ReceivableList
        data={receivables}
        accounts={accounts}
        categories={categories}
        hidden={hidden}
        onChanged={changed}
      />
      {ahead && (
        <ReceivablesForecastCard
          items={receivables.open}
          ahead={ahead}
          today={todayIso()}
          hidden={hidden}
        />
      )}
      <PayableList data={payables} accounts={accounts} hidden={hidden} onChanged={changed} />
      <CardDebts accounts={accounts} hidden={hidden} />
      <SplitRules accounts={accounts} onSplit={changed} />
    </div>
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
  onChanged: () => Promise<void>;
}) {
  const ask = useConfirm();
  const [editing, setEditing] = useState<string | null>(null);
  const [returning, setReturning] = useState<api.FinanceTransaction | null>(null);
  /** O avulso à espera de um lançamento: o que pagou ou o gasto de que veio. */
  const [linking, setLinking] = useState<{
    item: api.Receivable;
    side: "income" | "expense";
  } | null>(null);
  /** O acerto: `pick` escolhe a entrada; depois, o dinheiro escolhido. */
  const [settling, setSettling] = useState<"pick" | SettleSource | null>(null);
  /** Marcados para mudar de dia juntos; `null` fora desse modo. */
  const [chosen, setChosen] = useState<ReadonlySet<string> | null>(null);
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

  const save = async (
    item: api.Receivable | null,
    body: api.ReceivableInput,
    origin: api.FinanceTransaction | null,
  ) => {
    const ok = await run(() =>
      item?.id
        ? api.updateReceivable(item.id, body)
        : api.createReceivable(body, item?.expense?.id ?? null, origin?.id ?? null),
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
    run(() => api.updateReceivable(item.id ?? "", inputOf(item, { remind_on: day })));

  const dated = data.open.filter((item) => item.id !== null);
  const remindMany = async (day: string) => {
    const ids = dated.map((item) => item.id ?? "").filter((key) => chosen?.has(key));
    if (!(await run(() => api.remindAll(ids, day)))) return;
    setChosen(null);
    setNotice(
      `${count(ids.length, "cobrança mudou", "cobranças mudaram")} para ${formatDate(day)}.`,
    );
  };
  const toggle = (key: string) => {
    const next = new Set(chosen);
    if (!next.delete(key)) next.add(key);
    setChosen(next);
  };

  const link = async (entry: api.FinanceTransaction | null) => {
    if (!linking) return;
    const { item, side } = linking;
    const key = item.id ?? "";
    const ok = await run(() =>
      side === "expense"
        ? api.linkReceivable(key, entry?.id ?? "")
        : entry
          ? api.receiveWith(key, entry.id)
          : api.markReceived(key, true),
    );
    if (ok) setLinking(null);
  };

  const unlink = async (item: api.Receivable) => {
    const sure = await ask(
      `${formatMoney(item.amount, item.currency, hidden)} voltam a contar como gasto seu, no mês da compra. O valor continua a receber.`,
      { title: "Desligar do gasto?", confirmLabel: "Desligar" },
    );
    if (sure) await run(() => api.unlinkReceivable(item.id ?? ""));
  };

  return (
    <div className="flex flex-col gap-6">
      <PayingCard
        data={data}
        today={today}
        hidden={hidden}
        action={
          editing !== "new" && (
            <div className="flex flex-wrap gap-2">
              <Link href="/financas/pessoas" className={BTN_SECONDARY}>
                Extrato por pessoa
              </Link>
              {data.open.length > 0 && (
                <button type="button" onClick={() => setSettling("pick")} className={BTN_PRIMARY}>
                  Acertar com um Pix
                </button>
              )}
              {dated.length > 1 && chosen === null && (
                <button
                  type="button"
                  onClick={() => {
                    setEditing(null);
                    setChosen(new Set());
                  }}
                  className={BTN_SECONDARY}
                >
                  Mudar datas
                </button>
              )}
              <button
                type="button"
                onClick={() => setEditing("new")}
                className={data.open.length > 0 ? BTN_SECONDARY : BTN_PRIMARY}
              >
                Adicionar
              </button>
            </div>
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
            onSave={(body, origin) => void save(null, body, origin)}
            onCancel={() => setEditing(null)}
          />
        )}
        {data.open.length === 0 && editing !== "new" && (
          <p className="text-muted text-sm">
            Ninguém te deve nada por aqui. Emprestou dinheiro? Adicione. Pagou uma conta dividida?
            Em Lançamentos, abra o gasto e use “Dividir com pessoas”.
          </p>
        )}
        {chosen && (
          <RemindMany
            items={dated}
            chosen={chosen}
            busy={busy}
            hidden={hidden}
            onChoose={(ids) => setChosen(new Set(ids))}
            onSave={(day) => void remindMany(day)}
            onCancel={() => setChosen(null)}
          />
        )}
        {data.open.length > 0 && (
          <ul className="divide-line divide-y">
            {data.open.map((item) => {
              const when = remindText(item.remind_on, today);
              const reason = reasonOf(item);
              const due = dueText(item.due_on, today);
              const label = item.who ?? reason ?? "este valor";
              return (
                <li key={keyOf(item)} className="flex flex-col gap-3 py-4 first:pt-0 last:pb-0">
                  <div className="flex items-start justify-between gap-4">
                    {chosen && (
                      <label className="-my-2 -ml-2 flex size-11 shrink-0 items-center justify-center">
                        <input
                          type="checkbox"
                          disabled={item.id === null}
                          checked={chosen.has(item.id ?? "")}
                          onChange={() => toggle(item.id ?? "")}
                          className="accent-brand size-5"
                        />
                        <span className="sr-only">
                          Marcar {label}
                          {reason && reason !== label && `, ${reason}`}
                          {item.id === null && " (sem lembrete)"}
                        </span>
                      </label>
                    )}
                    <div className="min-w-0 flex-1">
                      <h3 className="font-semibold break-words">
                        {item.who ?? "Falta dizer quem"}
                      </h3>
                      <p className="text-muted text-sm break-words">
                        {[
                          reason,
                          item.expense &&
                            (item.note
                              ? `de ${entryOf(item.expense).name}, em ${formatDate(item.expense.posted_on)}`
                              : `pago em ${formatDate(item.expense.posted_on)}`),
                          item.expense && placeOf(item.expense, accounts),
                          item.lent_on && `emprestado em ${formatDate(item.lent_on)}`,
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
                      {due && <p className="text-muted text-sm">{due}</p>}
                      {item.details && (
                        <p className="mt-1 text-sm break-words whitespace-pre-line">
                          {item.details}
                        </p>
                      )}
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
                      onSave={(body) => void save(item, body, null)}
                      onCancel={() => setEditing(null)}
                    />
                  ) : chosen ? null : (
                    <div className="flex flex-wrap items-center gap-2">
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() =>
                          item.expense
                            ? setReturning(item.expense)
                            : setLinking({ item, side: "income" })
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
                          <LaterSelect
                            label={`Lembrar de novo de ${label}`}
                            busy={busy}
                            onPick={(day) => void later(item, day)}
                          />
                          {item.expense ? (
                            item.currency === "BRL" && (
                              <button
                                type="button"
                                disabled={busy}
                                onClick={() => void unlink(item)}
                                className={ROW_QUIET}
                              >
                                Desligar do gasto<span className="sr-only">: {label}</span>
                              </button>
                            )
                          ) : (
                            <button
                              type="button"
                              disabled={busy || item.monthly}
                              title={
                                item.monthly ? "O que se repete não vem de um gasto só" : undefined
                              }
                              onClick={() => setLinking({ item, side: "expense" })}
                              className={ROW_LINK}
                            >
                              Ligar a um lançamento<span className="sr-only">: {label}</span>
                            </button>
                          )}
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

      {data.credits.length > 0 && (
        <section aria-labelledby="adiantado" className={CARD}>
          <div>
            <h2 id="adiantado" className={CARD_TITLE}>
              Pagaram adiantado
            </h2>
            <p className={SUBTITLE}>
              Não conta como renda. O de uma compra parcelada quita cada parcela sozinho, quando a
              fatura chega.
            </p>
          </div>
          <ul className="divide-line divide-y text-sm">
            {data.credits.map((credit) => (
              <li
                key={credit.id}
                className="flex flex-wrap items-center justify-between gap-3 py-2.5"
              >
                <span className="min-w-0 flex-1 basis-56 break-words">
                  <strong className="font-medium">{credit.who}</strong>
                  <span className="text-muted">
                    {" "}
                    · {formatMoney(credit.amount, "BRL", hidden)}, recebido em{" "}
                    {formatDate(credit.received_on)}
                    {credit.purchase && `, para as parcelas de ${credit.purchase}`}
                  </span>
                </span>
                <span className="flex flex-wrap gap-2">
                  {data.open.length > 0 && (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() =>
                        setSettling({
                          body: { credit_id: credit.id },
                          title: `Crédito de ${credit.who}`,
                          amount: credit.amount,
                          who: credit.who,
                        })
                      }
                      className={ROW_ACTION}
                    >
                      Usar<span className="sr-only"> o crédito de {credit.who}</span>
                    </button>
                  )}
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void run(() => api.releaseCredit(credit.id))}
                    className={ROW_QUIET}
                  >
                    Era renda minha<span className="sr-only">: {credit.who}</span>
                  </button>
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {data.received.length > 0 && (
        <section aria-labelledby="ja-recebidos" className={CARD}>
          <div>
            <h2 id="ja-recebidos" className={CARD_TITLE}>
              Já recebidos
            </h2>
            <p className={SUBTITLE}>
              A entrada que você escolheu não conta como renda. Se foi engano, desfaça e escolha
              outra.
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
                    {item.income && `, por ${entryOf(item.income).name}`}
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
        open={linking !== null}
        onClose={() => setLinking(null)}
        title={linking?.side === "income" ? "Como você recebeu?" : "Ligar a um lançamento"}
      >
        {linking && (
          <div className="flex flex-col gap-4">
            <p className="text-muted text-sm">
              {linking.side === "income"
                ? "Se o dinheiro caiu numa conta, escolha a entrada: ela deixa de contar como renda. Se for menos que o total, o resto continua a receber."
                : "Escolha o gasto, ou o Pix que você mandou. Esta parte deixa de contar como gasto seu, e as devoluções ligadas a ele baixam o que falta."}
            </p>
            <p role="alert" className="text-loss text-sm empty:hidden">
              {error ?? ""}
            </p>
            <EntryPicker
              accounts={accounts}
              side={linking.side}
              amount={linking.item.amount}
              near={linking.side === "income" ? today : linking.item.since}
              hidden={hidden}
              busy={busy}
              onPick={(entry) => void link(entry)}
            />
            {linking.side === "income" && (
              <button
                type="button"
                disabled={busy}
                onClick={() => void link(null)}
                className={BTN_SECONDARY}
              >
                Recebi em dinheiro ou fora do app
              </button>
            )}
          </div>
        )}
      </Modal>

      <Modal
        open={settling !== null}
        onClose={() => setSettling(null)}
        title={settling === "pick" ? "Qual Pix você recebeu?" : "O que este dinheiro paga?"}
      >
        <RevealGate hidden={hidden}>
          {settling === "pick" ? (
            <EntryPicker
              accounts={accounts}
              side="income"
              amount={ANY_AMOUNT}
              near={today}
              hidden={hidden}
              busy={busy}
              onPick={(entry) =>
                setSettling({
                  body: { income_id: entry.id },
                  title: `${entryOf(entry).name}, em ${formatDate(entry.posted_on)}`,
                  amount: leftOf(entry),
                  who: null,
                })
              }
            />
          ) : (
            settling && (
              <SettlePanel
                source={settling}
                onDone={async (text) => {
                  setSettling(null);
                  await onChanged();
                  setNotice(text);
                }}
              />
            )
          )}
        </RevealGate>
      </Modal>

      <Modal
        open={returning !== null}
        onClose={() => setReturning(null)}
        title="Qual entrada devolveu este gasto?"
        large
      >
        {returning && (
          <RevealGate hidden={hidden}>
            <EntryEditor
              id={returning.id}
              showLinks
              accounts={accounts}
              categories={categories}
              onChanged={onChanged}
              onClose={() => setReturning(null)}
            />
          </RevealGate>
        )}
      </Modal>
    </div>
  );
}
