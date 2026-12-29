"use client";

import { useCallback } from "react";

import { MoneyInput } from "@/components/number-input";
import { BTN_SECONDARY, FIELD, LABEL, NOTICE, ROW_LINK } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import {
  type DebtDraft,
  type Draft,
  debtsLeft,
  linkDebt,
  MAX_DEBTS,
  newDebt,
} from "@/lib/entry-editor";
import { formatDate } from "@/lib/format";
import { whenFree } from "@/lib/when-free";

/** "Paguei o que eu devia": as compras de outra pessoa que este dinheiro paga. */
export function DebtsSection({
  draft,
  set,
  money,
}: {
  draft: Draft;
  set: (patch: Partial<Draft>) => void;
  money: (value: string) => string;
}) {
  const load = useCallback(() => whenFree(api.getPayables), []);
  const { state, reload } = useResource(load);
  const taken = new Set(draft.debts.map((debt) => debt.id));
  const open = state.kind === "ready" ? state.data.open.filter((item) => !taken.has(item.id)) : [];
  const left = debtsLeft(draft);
  const change = (index: number, patch: Partial<DebtDraft>) =>
    set({ debts: draft.debts.map((debt, i) => (i === index ? { ...debt, ...patch } : debt)) });
  return (
    <div className="flex flex-col gap-4">
      {state.kind === "error" && (
        <p className="text-sm">
          Não deu para ler o que você já anotou.{" "}
          <button type="button" onClick={() => void reload()} className={ROW_LINK}>
            Tentar de novo
          </button>
        </p>
      )}
      {open.length > 0 && (
        <div className="text-sm">
          <p className="font-medium">O que você já anotou que deve</p>
          <ul className="divide-line divide-y">
            {open.map((item) => (
              <li key={item.id} className="flex items-center gap-3 py-2">
                <div className="min-w-0 flex-1">
                  <p className="font-medium break-words">{item.who}</p>
                  <p className="text-muted break-words">
                    {[item.note, item.bought_on && formatDate(item.bought_on)]
                      .filter(Boolean)
                      .join(" · ")}
                  </p>
                </div>
                <span className="shrink-0 tabular-nums">{money(item.amount)}</span>
                <button
                  type="button"
                  disabled={draft.debts.length >= MAX_DEBTS}
                  onClick={() => set({ debts: linkDebt(draft, item) })}
                  className={ROW_LINK}
                >
                  É esta<span className="sr-only">: {item.note ?? item.who}</span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
      {draft.debts.map((debt, i) => (
        <fieldset key={debt.id ?? `nova-${i}`} className="border-line rounded-xl border p-4">
          <legend className="sr-only">{debt.note || `Compra ${i + 1}`}</legend>
          <div className="grid gap-4 sm:grid-cols-2">
            {debt.id === null ? (
              <>
                <label className={LABEL}>
                  Quem comprou para você
                  <input
                    value={debt.who}
                    maxLength={60}
                    onChange={(e) => change(i, { who: e.target.value })}
                    placeholder="Meu irmão"
                    className={FIELD}
                  />
                </label>
                <label className={LABEL}>
                  O que a pessoa comprou
                  <input
                    value={debt.note}
                    maxLength={120}
                    onChange={(e) => change(i, { note: e.target.value })}
                    placeholder="Batata"
                    className={FIELD}
                  />
                </label>
                <label className={LABEL}>
                  Dia da compra (opcional)
                  <input
                    type="date"
                    value={debt.bought_on}
                    onChange={(e) => change(i, { bought_on: e.target.value })}
                    className={FIELD}
                  />
                </label>
              </>
            ) : (
              <div className="min-w-0 self-center text-sm">
                <p className="font-medium break-words">{debt.who}</p>
                <p className="text-muted break-words">
                  {[debt.note, debt.bought_on && formatDate(debt.bought_on)]
                    .filter(Boolean)
                    .join(" · ")}
                </p>
              </div>
            )}
            <label className={LABEL}>
              Quanto deste pagamento
              <MoneyInput
                value={debt.amount}
                onChange={(e) => change(i, { amount: e.target.value })}
                placeholder={left ? "O valor inteiro" : ""}
                className={FIELD}
              />
            </label>
          </div>
          {(debt.id !== null || draft.debts.length > 1) && (
            <button
              type="button"
              onClick={() => set({ debts: draft.debts.filter((_, j) => j !== i) })}
              className={`${ROW_LINK} mt-2 -ml-3`}
            >
              Tirar<span className="sr-only"> {debt.note || debt.who}</span>
            </button>
          )}
        </fieldset>
      ))}
      <button
        type="button"
        disabled={draft.debts.length >= MAX_DEBTS}
        onClick={() => set({ debts: [...draft.debts, newDebt()] })}
        className={`${BTN_SECONDARY} self-start`}
      >
        {draft.debts.length === 0 ? "Anotar a compra" : "Pôr outra compra"}
      </button>
      <p className={NOTICE}>
        O gasto é este pagamento: ele conta uma vez, na categoria dele. Não lance a compra também.
      </p>
    </div>
  );
}
