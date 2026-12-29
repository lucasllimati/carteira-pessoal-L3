"use client";

import { useId, useState } from "react";

import { MoneyInput } from "@/components/number-input";
import { Segmented } from "@/components/segmented";
import { BTN_PRIMARY, BTN_SECONDARY, FIELD, LABEL, ROW_LINK } from "@/components/ui";
import { addDays } from "@/lib/agenda";
import type { FinanceAccount, Subcategory } from "@/lib/api";
import { type Draft, type MissingDraft, missingProblem, missingRest } from "@/lib/entry-editor";
import { entryOf } from "@/lib/entry-name";
import type { FinanceCategory } from "@/lib/finance";
import { formatDate } from "@/lib/format";
import { parseDecimalInput, todayIso } from "@/lib/forms";
import { leftOf } from "@/lib/reconcile";

import { EntryPicker } from "./entry-picker";
import { SubcategoryField } from "./subcategory-field";

/** O outro lado que ainda não está no app: a compra devolvida ou a entrada que devolveu. */
export function MissingForm({
  draft,
  value,
  accounts,
  categories,
  subcategories,
  money,
  brl,
  onChange,
  onAdd,
  onCancel,
  onSubcategories,
}: {
  draft: Draft;
  value: MissingDraft;
  /** Só as da mesma moeda do lançamento. */
  accounts: FinanceAccount[];
  categories: FinanceCategory[];
  subcategories: Subcategory[];
  money: (value: string) => string;
  brl: boolean;
  onChange: (value: MissingDraft) => void;
  onAdd: () => void;
  onCancel: () => void;
  onSubcategories: () => Promise<void>;
}) {
  const key = useId();
  const [error, setError] = useState<string | null>(null);
  const purchase = draft.direction === "in";
  const set = (patch: Partial<MissingDraft>) => {
    setError(null);
    onChange({ ...value, ...patch });
  };
  const card = accounts.find((a) => a.id === value.account_id)?.kind === "credit_card";
  const kind = purchase || card ? "expense" : "income";
  const options = categories.filter((c) => c.kind === kind && !c.neutral);
  const rest = purchase ? missingRest(draft, value) : null;
  const amount = parseDecimalInput(value.amount, 2);
  const priced = amount !== null && !amount.startsWith("-") && !/^0(\.0*)?$/.test(amount);

  function add() {
    const problem = missingProblem(draft, value);
    if (problem) return setError(problem);
    onAdd();
  }

  return (
    <div
      role="group"
      aria-labelledby={`${key}-titulo`}
      className="border-line flex flex-col gap-4 rounded-xl border p-4"
      onKeyDown={(event) => {
        // Enter num campo daqui adiciona; não salva o lançamento em volta.
        if (event.key !== "Enter" || event.defaultPrevented) return;
        if (!(event.target instanceof HTMLInputElement)) return;
        event.preventDefault();
        add();
      }}
    >
      <p id={`${key}-titulo`} className="font-semibold">
        {purchase ? "A compra que este dinheiro devolveu" : "A entrada que devolveu este gasto"}
      </p>
      <div className="grid gap-4 sm:grid-cols-2">
        <label className={`${LABEL} sm:col-span-2`}>
          {purchase ? "O que foi a compra" : "De onde veio"}
          <input
            autoFocus
            value={value.name}
            maxLength={80}
            onChange={(e) => set({ name: e.target.value })}
            placeholder={purchase ? "Supermercado" : "Dinheiro na mão"}
            aria-describedby={error ? `${key}-erro` : undefined}
            className={FIELD}
          />
        </label>
        <label className={LABEL}>
          {purchase ? "Valor da compra" : "Valor recebido"}
          <MoneyInput
            value={value.amount}
            onChange={(e) => set({ amount: e.target.value })}
            className={FIELD}
          />
        </label>
        <label className={LABEL}>
          {purchase ? "Data da compra" : "Data"}
          <input
            type="date"
            value={value.posted_on}
            onChange={(e) => set({ posted_on: e.target.value })}
            className={FIELD}
          />
        </label>
        <label className={`${LABEL} sm:col-span-2`}>
          Conta ou cartão
          <select
            value={value.account_id}
            onChange={(e) =>
              set({ account_id: e.target.value, category_id: "", subcategory_id: "" })
            }
            className={FIELD}
          >
            {accounts.map((a) => (
              <option key={a.id} value={a.id}>
                {a.name}
              </option>
            ))}
          </select>
        </label>
        <label className={LABEL}>
          Categoria (opcional)
          <select
            value={value.category_id}
            onChange={(e) => set({ category_id: e.target.value, subcategory_id: "" })}
            className={FIELD}
          >
            <option value="">Pelas regras</option>
            {options.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </label>
        <SubcategoryField
          category={value.category_id}
          value={value.subcategory_id}
          options={subcategories}
          onChange={(subcategory_id) => set({ subcategory_id })}
          onCreated={onSubcategories}
        />
        <label className={LABEL}>
          Quem devolveu (opcional)
          <input
            value={value.who}
            maxLength={60}
            onChange={(e) => set({ who: e.target.value })}
            className={FIELD}
          />
        </label>
        <label className={LABEL}>
          Observação (opcional)
          <input
            value={value.note}
            maxLength={500}
            onChange={(e) => set({ note: e.target.value })}
            className={FIELD}
          />
        </label>
      </div>
      {purchase && (
        <div className="flex flex-col gap-2 text-sm">
          <p className="font-medium">Ela está dentro de uma fatura que você já pagou?</p>
          <Segmented
            label="Ela está dentro de uma fatura que você já pagou?"
            value={value.within ? "yes" : "no"}
            onChange={(choice) => set({ within: choice === "yes" })}
            options={[
              { value: "no", label: "Não" },
              { value: "yes", label: "Sim, tirar de lá" },
            ]}
          />
          {!value.within ? (
            <p className="text-muted">Entra como um gasto novo.</p>
          ) : value.payment ? (
            <p>
              Sai de <strong className="font-semibold">{value.payment.name}</strong>, de{" "}
              {formatDate(value.payment.posted_on)}. O pagamento passa a contar só o resto, e nada
              conta duas vezes.{" "}
              <button type="button" onClick={() => set({ payment: null })} className={ROW_LINK}>
                Trocar
              </button>
            </p>
          ) : !brl ? (
            <p className="text-muted">
              Para tirar de uma fatura em outra moeda, ligue antes o pagamento dela e toque em
              “Separar só a compra”.
            </p>
          ) : priced && amount ? (
            <EntryPicker
              side="expense"
              amount={amount}
              near={draft.posted_on}
              hidden={false}
              busy={false}
              onPick={(item) =>
                set({
                  payment: {
                    id: item.id,
                    name: entryOf(item).name,
                    posted_on: item.posted_on,
                    room: leftOf(item),
                  },
                })
              }
            />
          ) : (
            <p className="text-muted">Informe o valor antes.</p>
          )}
        </div>
      )}
      {rest !== null && (
        <div className="flex flex-col gap-3 text-sm">
          <p className="font-medium">Faltam {money(rest)} desta compra. Esse resto é…</p>
          <Segmented
            label="O resto da compra"
            value={value.rest}
            onChange={(choice) =>
              set({ rest: choice, remind_on: value.remind_on || addDays(todayIso(), 7) })
            }
            options={[
              { value: "mine", label: "Gasto meu" },
              { value: "owed", label: "Ainda a receber" },
            ]}
          />
          {value.rest === "owed" && (
            <label className={LABEL}>
              Lembrar de cobrar em
              <input
                type="date"
                value={value.remind_on}
                onChange={(e) => set({ remind_on: e.target.value })}
                className={`${FIELD} sm:w-52`}
              />
            </label>
          )}
        </div>
      )}
      <p id={`${key}-erro`} role="alert" className="text-loss text-sm empty:hidden">
        {error ?? ""}
      </p>
      <div className="flex flex-wrap gap-3">
        <button type="button" onClick={add} className={BTN_PRIMARY}>
          Adicionar
        </button>
        <button type="button" onClick={onCancel} className={BTN_SECONDARY}>
          Cancelar
        </button>
      </div>
    </div>
  );
}
