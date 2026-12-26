"use client";

import { useCallback, useEffect, useId, useState } from "react";

import { MoneyInput } from "@/components/number-input";
import { BTN_PRIMARY, BTN_SECONDARY, FIELD, LABEL, NOTICE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { entryName } from "@/lib/entry-name";
import type { FinanceCategory } from "@/lib/finance";
import { formatDate, formatMoney } from "@/lib/format";
import { DECIMAL_HINT, parseDecimalInput } from "@/lib/forms";
import { leftOf, linkMath } from "@/lib/reconcile";
import { whenFree } from "@/lib/when-free";

import type { Run } from "./resolve-panel";
import { TransactionForm } from "./transaction-form";

const REASONS: Record<api.MatchReason, string> = {
  shared: "falta receber",
  habit: "como da outra vez",
  amount: "o valor combina",
};
/** Quanto espera depois da última tecla para buscar. */
const TYPING_MS = 350;

/**
 * O outro lado de um reembolso, de qualquer período: o gasto que a entrada devolve ou a
 * entrada que devolveu o gasto. Não existe ainda? Cria ali mesmo, já ligado.
 */
export function MatchPicker({
  item,
  accounts,
  categories,
  hidden,
  busy,
  onAnswer,
}: {
  item: api.FinanceTransaction;
  accounts: api.FinanceAccount[];
  categories: FinanceCategory[];
  hidden: boolean;
  busy: boolean;
  onAnswer: Run;
}) {
  const key = useId();
  const out = item.amount.startsWith("-");
  const [typed, setTyped] = useState("");
  const [search, setSearch] = useState("");
  useEffect(() => {
    const timer = setTimeout(() => setSearch(typed.trim()), TYPING_MS);
    return () => clearTimeout(timer);
  }, [typed]);
  const load = useCallback(
    async () => ({ search, ...(await whenFree(() => api.getMatches(item.id, search))) }),
    [item.id, search],
  );
  const { state, reload } = useResource(load);
  const [chosen, setChosen] = useState<api.FinanceTransaction | null>(null);
  const [part, setPart] = useState("");
  const [creating, setCreating] = useState(false);
  const usable = accounts.filter((a) => !a.archived && a.currency === item.currency);

  const link = (other: string, amount: string | null) =>
    out
      ? api.linkReimbursement(item.id, other, amount)
      : api.linkReimbursement(other, item.id, amount);

  if (creating)
    return (
      <div className="flex flex-col gap-4">
        <p className={NOTICE}>
          O lançamento novo muda o saldo da conta escolhida. Se ele ainda vai chegar num extrato ou
          numa fatura, importe o arquivo em vez de criar, para não contar duas vezes.
        </p>
        <TransactionForm
          saved={null}
          initial={{
            amount: leftOf(item),
            posted_on: item.posted_on,
            direction: out ? "in" : "out",
          }}
          accounts={usable}
          categories={categories}
          onSaved={async (id) => {
            // Criado: se a ligação falhar, volta à lista, onde ele já aparece.
            if (!(await onAnswer(() => link(id, null)))) {
              setCreating(false);
              await reload();
            }
          }}
        />
        <button
          type="button"
          onClick={() => setCreating(false)}
          className={`${BTN_SECONDARY} self-start`}
        >
          Voltar para a lista
        </button>
      </div>
    );

  const items = state.kind === "ready" ? state.data.items : [];
  // A resposta ainda é a da busca anterior: apaga a lista até a nova chegar.
  const stale = state.kind === "ready" && state.data.search !== typed.trim();
  // Mudou a busca e o escolhido saiu da lista: não liga o que não se vê.
  const picked = items.find((m) => m.transaction.id === chosen?.id)?.transaction ?? null;
  const amount = part.trim() === "" ? null : parseDecimalInput(part, 2);
  const invalid = part.trim() !== "" && amount === null;
  const math =
    picked === null
      ? null
      : out
        ? linkMath(picked, item, amount ?? undefined)
        : linkMath(item, picked, amount ?? undefined);
  const money = (value: string) => formatMoney(value, item.currency, hidden);

  return (
    <form
      className="flex flex-col gap-3"
      onSubmit={(event) => {
        event.preventDefault();
        if (picked && math && !invalid && !math.tooMuch)
          void onAnswer(() => link(picked.id, amount));
      }}
    >
      <div>
        <label htmlFor={`${key}-busca`} className={LABEL}>
          {out ? "Qual entrada devolveu este gasto?" : "O que você tinha pago?"}
        </label>
        <input
          id={`${key}-busca`}
          type="search"
          value={typed}
          maxLength={60}
          onChange={(e) => setTyped(e.target.value)}
          placeholder="Nome ou valor, de qualquer mês"
          className={FIELD}
        />
      </div>
      {state.kind === "loading" && (
        <div role="status" className="bg-mist h-24 animate-pulse rounded-xl">
          <span className="sr-only">Procurando…</span>
        </div>
      )}
      {state.kind === "error" && (
        <p className="text-sm">
          Não deu para procurar agora.{" "}
          <button
            type="button"
            onClick={() => void reload()}
            className="text-brand font-medium hover:underline"
          >
            Tentar de novo
          </button>
        </p>
      )}
      {state.kind === "ready" && items.length === 0 && (
        <p className="text-muted text-sm">
          {search === ""
            ? out
              ? "Nenhuma entrada para ligar."
              : "Nenhum gasto para ligar."
            : "Nada com esse nome ou valor."}
        </p>
      )}
      {items.length > 0 && (
        <fieldset
          aria-busy={stale}
          className={`divide-line max-h-72 divide-y overflow-y-auto ${stale ? "opacity-40" : ""}`}
        >
          <legend className="sr-only">{out ? "Entradas" : "Gastos"}</legend>
          {items.map(({ transaction: other, reason }) => {
            const { name, how } = entryName(other.description);
            return (
              <label
                key={other.id}
                className="flex min-h-11 cursor-pointer items-center gap-3 py-2 text-sm"
              >
                <input
                  type="radio"
                  name={`${key}-outro`}
                  checked={picked?.id === other.id}
                  onChange={() => setChosen(other)}
                  className="accent-brand size-4 shrink-0"
                />
                <span className="min-w-0 flex-1">
                  <span className="block font-medium break-words">{name}</span>
                  <span className="text-muted block">
                    {[formatDate(other.posted_on), how].filter(Boolean).join(" · ")}
                  </span>
                  {reason && (
                    <span className="bg-gain/10 text-gain mt-0.5 inline-block rounded-full px-2 py-0.5 text-xs font-medium">
                      {REASONS[reason]}
                    </span>
                  )}
                </span>
                <span className="shrink-0 tabular-nums">{money(leftOf(other))}</span>
              </label>
            );
          })}
        </fieldset>
      )}
      {state.kind === "ready" && state.data.more && (
        <p className="text-muted text-xs">
          Aqui estão os mais perto da data. Busque para achar os outros.
        </p>
      )}
      {picked && math && (
        <>
          <p role="status" className={NOTICE}>
            {math.tooMuch
              ? "Esse valor passa do que sobra de um dos dois lados."
              : `${money(math.linked)} são devolução. ${
                  math.expenseLeft === "0.00"
                    ? "O gasto fica zerado para você"
                    : `Do gasto, ficam ${money(math.expenseLeft)} seus`
                }${
                  math.incomeLeft === "0.00"
                    ? "."
                    : ` e sobram ${money(math.incomeLeft)} da entrada.`
                }`}
          </p>
          <details className="text-sm">
            <summary className="text-brand focus-visible:outline-brand w-fit cursor-pointer py-1 font-medium focus-visible:outline-2">
              Só uma parte é devolução
            </summary>
            <label htmlFor={`${key}-parte`} className={`${LABEL} mt-2`}>
              Quanto
            </label>
            <MoneyInput
              id={`${key}-parte`}
              value={part}
              onChange={(e) => setPart(e.target.value)}
              aria-invalid={invalid}
              className={`${FIELD} sm:w-52`}
            />
            {invalid && <p className="text-loss mt-1">Valor inválido: {DECIMAL_HINT}.</p>}
          </details>
        </>
      )}
      <div className="flex flex-wrap gap-3">
        <button
          type="submit"
          disabled={busy || stale || picked === null || invalid || (math?.tooMuch ?? true)}
          className={BTN_PRIMARY}
        >
          Ligar os dois
        </button>
        {usable.length > 0 && (
          <button type="button" onClick={() => setCreating(true)} className={BTN_SECONDARY}>
            {out ? "Não está aqui: criar a entrada" : "Não está aqui: criar o gasto"}
          </button>
        )}
      </div>
    </form>
  );
}
