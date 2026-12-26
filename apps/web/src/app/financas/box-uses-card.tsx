"use client";

import { useCallback, useState } from "react";

import { LoadError } from "@/components/load-error";
import { Modal } from "@/components/modal";
import { BTN_PRIMARY, BTN_SECONDARY, CARD, CARD_TITLE, ROW_LINK, SUBTITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { subtractMoney, sumMoney } from "@/lib/decimal";
import { entryOf } from "@/lib/entry-name";
import { formatDate, formatMoney } from "@/lib/format";
import { pick } from "@/lib/plural";
import { whenFree } from "@/lib/when-free";

import type { Run } from "./resolve-panel";

const positive = (value: string) => value.replace("-", "");
const paid = (items: api.FinanceTransaction[]) => sumMoney(items.map((e) => positive(e.amount)));

/**
 * Tirou da caixinha para pagar uma ou mais compras: liga o resgate a elas. O gasto continua
 * contando; a ligação só diz de onde veio o dinheiro.
 */
export function BoxUsesCard({
  data,
  hidden,
  busy,
  run,
}: {
  data: api.BoxUses;
  hidden: boolean;
  busy: boolean;
  run: Run;
}) {
  const [choosing, setChoosing] = useState<api.FinanceTransaction | null>(null);
  if (data.items.length === 0) return null;
  const brl = (value: string) => formatMoney(value, "BRL", hidden);
  const suggested = data.items.filter((item) => item.suggested);
  const linked = data.items.filter((item) => !item.suggested && item.expenses.length > 0);
  const loose = data.items.filter((item) => item.expenses.length === 0);
  const accept = (items: api.BoxUse[]) =>
    void run(async () => {
      for (const item of items)
        await api.setBoxUses(
          item.withdrawal.id,
          item.expenses.map((e) => e.id),
        );
    });
  const choose = (item: api.BoxUse, label: string) => (
    <button
      type="button"
      disabled={busy}
      onClick={() => setChoosing(item.withdrawal)}
      className={ROW_LINK}
    >
      {label}
      <span className="sr-only"> do resgate de {formatDate(item.withdrawal.posted_on)}</span>
    </button>
  );

  return (
    <section aria-labelledby="pago-caixinha" className={CARD}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1 basis-64">
          <h2 id="pago-caixinha" className={CARD_TITLE}>
            O que você pagou com a caixinha
          </h2>
          <p className={SUBTITLE}>
            {data.covered === "0.00" ? (
              "Ligue cada resgate às compras que ele pagou."
            ) : (
              <>
                <strong className="text-ink font-semibold">{brl(data.covered)}</strong> dos gastos
                saíram do que estava guardado.
              </>
            )}{" "}
            A compra continua contando como gasto.
          </p>
        </div>
        {suggested.length > 1 && (
          <button
            type="button"
            disabled={busy}
            onClick={() => accept(suggested)}
            className={BTN_PRIMARY}
          >
            Aceitar as {suggested.length}
          </button>
        )}
      </div>

      {suggested.length > 0 && (
        <ul className="flex flex-col gap-3">
          {suggested.map((item) => (
            <li key={item.withdrawal.id} className="bg-mist flex flex-col gap-2 rounded-xl p-4">
              <p className="text-sm">
                Em {formatDate(item.withdrawal.posted_on)} você tirou{" "}
                <strong className="font-semibold">{brl(item.withdrawal.amount)}</strong>. Foi para
                pagar {pick(item.expenses.length, "esta compra", "estas compras")}?
              </p>
              <Expenses item={item} hidden={hidden} />
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => accept([item])}
                  className={`${BTN_SECONDARY} bg-surface`}
                >
                  Sim, foi isso
                  <span className="sr-only">
                    {" "}
                    (resgate de {formatDate(item.withdrawal.posted_on)})
                  </span>
                </button>
                {choose(item, "Foi outra coisa")}
              </div>
            </li>
          ))}
        </ul>
      )}

      {linked.length > 0 && (
        <details open={suggested.length === 0} className="text-sm">
          <summary className="focus-visible:outline-brand min-h-11 cursor-pointer py-2.5 font-medium focus-visible:outline-2">
            Já ligados ({linked.length})
          </summary>
          <ul className="divide-line divide-y">
            {linked.map((item) => (
              <li key={item.withdrawal.id} className="flex flex-col gap-1 py-3">
                <p>
                  Resgate de{" "}
                  <strong className="font-semibold">{brl(item.withdrawal.amount)}</strong> em{" "}
                  {formatDate(item.withdrawal.posted_on)}
                </p>
                <Expenses item={item} hidden={hidden} />
                <div className="-ml-3 flex flex-wrap">
                  {choose(item, "Mudar")}
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void run(() => api.setBoxUses(item.withdrawal.id, []))}
                    className={ROW_LINK}
                  >
                    Desfazer
                    <span className="sr-only">
                      {" "}
                      o resgate de {formatDate(item.withdrawal.posted_on)}
                    </span>
                  </button>
                </div>
              </li>
            ))}
          </ul>
        </details>
      )}

      {loose.length > 0 && (
        <details className="text-sm">
          <summary className="focus-visible:outline-brand min-h-11 cursor-pointer py-2.5 font-medium focus-visible:outline-2">
            Resgates sem compra ligada ({loose.length})
          </summary>
          <ul className="divide-line divide-y">
            {loose.map((item) => (
              <li
                key={item.withdrawal.id}
                className="flex flex-wrap items-center justify-between gap-2 py-2"
              >
                <span>
                  {formatDate(item.withdrawal.posted_on)} ·{" "}
                  <strong className="font-semibold">{brl(item.withdrawal.amount)}</strong>
                </span>
                {choose(item, "Escolher as compras")}
              </li>
            ))}
          </ul>
        </details>
      )}

      <Modal
        open={choosing !== null}
        onClose={() => setChoosing(null)}
        title="O que este resgate pagou?"
      >
        {choosing && (
          <Chooser
            key={choosing.id}
            withdrawal={choosing}
            chosen={
              data.items.find((i) => i.withdrawal.id === choosing.id)?.expenses.map((e) => e.id) ??
              []
            }
            hidden={hidden}
            busy={busy}
            onSave={async (ids) => {
              if (await run(() => api.setBoxUses(choosing.id, ids))) setChoosing(null);
            }}
          />
        )}
      </Modal>
    </section>
  );
}

/** Quanto sobrou do resgate, ou quanto a compra passou dele; vazio quando bate. */
export function gapText(taken: string, total: string, money: (value: string) => string): string {
  const gap = subtractMoney(taken, total);
  if (gap === "0.00") return "";
  return gap.startsWith("-")
    ? `Passou ${money(positive(gap))} do resgate.`
    : `Sobram ${money(gap)}.`;
}

function Expenses({ item, hidden }: { item: api.BoxUse; hidden: boolean }) {
  const money = (value: string) => formatMoney(value, item.withdrawal.currency, hidden);
  const gap = hidden ? "" : gapText(item.withdrawal.amount, paid(item.expenses), money);
  return (
    <>
      <ul className="text-sm">
        {item.expenses.map((expense) => (
          <li key={expense.id} className="flex justify-between gap-4 py-1">
            <span className="min-w-0 break-words">
              {entryOf(expense).name}
              <span className="text-muted"> · {formatDate(expense.posted_on)}</span>
            </span>
            <span className="font-medium tabular-nums">{money(positive(expense.amount))}</span>
          </li>
        ))}
      </ul>
      {gap && <p className="text-muted text-sm">{gap}</p>}
    </>
  );
}

function Chooser({
  withdrawal,
  chosen,
  hidden,
  busy,
  onSave,
}: {
  withdrawal: api.FinanceTransaction;
  chosen: string[];
  hidden: boolean;
  busy: boolean;
  onSave: (ids: string[]) => Promise<void>;
}) {
  const load = useCallback(() => whenFree(() => api.getBoxOptions(withdrawal.id)), [withdrawal.id]);
  const { state, reload } = useResource(load);
  const [ids, setIds] = useState<ReadonlySet<string>>(new Set(chosen));
  const money = (value: string) => formatMoney(value, withdrawal.currency, hidden);
  if (state.kind === "loading")
    return (
      <div role="status" className="bg-mist h-40 animate-pulse rounded-xl">
        <span className="sr-only">Procurando as compras…</span>
      </div>
    );
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  const picked = state.data.filter((e) => ids.has(e.id));
  const total = paid(picked);
  return (
    <form
      className="flex flex-col gap-4"
      onSubmit={(event) => {
        event.preventDefault();
        void onSave(picked.map((e) => e.id));
      }}
    >
      <p className="text-sm">
        Você tirou <strong className="font-semibold">{money(withdrawal.amount)}</strong> em{" "}
        {formatDate(withdrawal.posted_on)}. Marque o que pagou com esse dinheiro.
      </p>
      {state.data.length === 0 ? (
        <p className="text-muted text-sm">Nenhuma saída desta conta perto desse dia.</p>
      ) : (
        <ul className="divide-line max-h-80 divide-y overflow-y-auto text-sm">
          {state.data.map((expense) => (
            <li key={expense.id}>
              <label className="flex min-h-11 cursor-pointer items-center gap-3 py-2">
                <input
                  type="checkbox"
                  checked={ids.has(expense.id)}
                  onChange={(e) => {
                    const next = new Set(ids);
                    if (e.target.checked) next.add(expense.id);
                    else next.delete(expense.id);
                    setIds(next);
                  }}
                  className="accent-brand size-4 shrink-0"
                />
                <span className="min-w-0 flex-1 break-words">
                  {entryOf(expense).name}
                  <span className="text-muted"> · {formatDate(expense.posted_on)}</span>
                </span>
                <span className="font-medium tabular-nums">{money(positive(expense.amount))}</span>
              </label>
            </li>
          ))}
        </ul>
      )}
      <p role="status" className="text-sm">
        {picked.length === 0
          ? "Nada marcado: o resgate fica sem compra ligada."
          : `Marcadas: ${money(total)}. ${hidden ? "" : gapText(withdrawal.amount, total, money) || "Bate certinho."}`}
      </p>
      <button type="submit" disabled={busy} className={`${BTN_PRIMARY} self-start`}>
        Salvar
      </button>
    </form>
  );
}
