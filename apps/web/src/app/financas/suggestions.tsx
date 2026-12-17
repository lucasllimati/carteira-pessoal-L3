"use client";

import { useState } from "react";

import { FIELD, PRIMARY } from "@/components/trade-form";
import * as api from "@/lib/api";
import { recurrenceText, suggestionName, type FinanceCategory } from "@/lib/finance";
import { formatMoney, formatMonthLong } from "@/lib/format";
import { count } from "@/lib/plural";

/**
 * Sugestões pelo histórico (Finanças): nada é gravado sem a pessoa aceitar. Cada linha
 * traz a categoria sugerida num seletor (dá para trocar antes) e um botão que cria a
 * previsão ou a regra. Com os valores ocultos, os valores somem e não dá para aceitar
 * (o resto de Finanças também não grava oculto).
 */
export function RecurringSuggestions({
  items,
  categories,
  hidden,
  onAccepted,
}: {
  items: api.RecurringSuggestion[];
  categories: FinanceCategory[];
  hidden: boolean;
  onAccepted: () => Promise<void>;
}) {
  const expense = categories.filter((c) => c.kind === "expense");
  if (items.length === 0 || expense.length === 0) return null;
  return (
    <section aria-labelledby="gastos-que-voltam" className="flex flex-col gap-3">
      <div>
        <h2 id="gastos-que-voltam" className="font-display text-lg font-semibold">
          Gastos que voltam
        </h2>
        <p className="text-muted text-sm">
          Encontrados no seu histórico: o mesmo gasto a intervalos iguais, com valores parecidos.
          Assinaturas esquecidas costumam aparecer aqui. Adicione como previsão o que continua.
        </p>
      </div>
      <ul className="bg-surface divide-line divide-y rounded-2xl">
        {items.map((item) => (
          <SuggestionRow
            key={item.pattern}
            title={suggestionName(item.pattern)}
            detail={`${recurrenceText({ start: item.next, every_months: item.every_months, end: null })} · último em ${formatMonthLong(item.last)} · ${item.count} vezes`}
            amount={formatMoney(item.amount, "BRL", hidden)}
            categories={expense}
            suggested={item.category_id}
            hidden={hidden}
            action="Adicionar previsão"
            done="Previsão adicionada."
            onAccept={async (category) => {
              await api.createForecast({
                name: suggestionName(item.pattern),
                category_id: category,
                amount: item.amount,
                start: item.next,
                every_months: item.every_months,
                end: null,
              });
              await onAccepted();
            }}
          />
        ))}
      </ul>
    </section>
  );
}

export function RuleSuggestions({
  items,
  categories,
  hidden,
  onAccepted,
}: {
  items: api.RuleSuggestion[];
  categories: FinanceCategory[];
  hidden: boolean;
  onAccepted: (recategorized: number) => Promise<void>;
}) {
  if (items.length === 0 || categories.length === 0) return null;
  return (
    <section aria-labelledby="textos-repetidos" className="flex flex-col gap-3">
      <div>
        <h2 id="textos-repetidos" className="font-display text-lg font-semibold">
          Textos que se repetem
        </h2>
        <p className="text-muted text-sm">
          Lançamentos com o mesmo texto que nenhuma regra pega. Quando você já escolheu a mesma
          categoria para eles, ela vem marcada.
        </p>
      </div>
      <ul className="bg-surface divide-line divide-y rounded-2xl">
        {items.map((item) => (
          <SuggestionRow
            key={item.pattern}
            title={item.pattern}
            detail={count(item.count, "lançamento")}
            amount={null}
            categories={categories}
            suggested={item.category_id}
            hidden={hidden}
            action="Criar regra"
            done="Regra criada."
            onAccept={async (category) => {
              const result = await api.createFinanceRule({
                pattern: item.pattern,
                category_id: category,
                account_id: null,
                min_amount: null,
                max_amount: null,
              });
              await onAccepted(result.recategorized);
            }}
          />
        ))}
      </ul>
    </section>
  );
}

function SuggestionRow({
  title,
  detail,
  amount,
  categories,
  suggested,
  hidden,
  action,
  done,
  onAccept,
}: {
  title: string;
  detail: string;
  amount: string | null;
  categories: FinanceCategory[];
  suggested: string | null;
  hidden: boolean;
  action: string;
  done: string;
  onAccept: (category: string) => Promise<void>;
}) {
  const [category, setCategory] = useState(suggested ?? "");
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function accept() {
    if (!category) {
      setMessage("Escolha a categoria.");
      return;
    }
    setBusy(true);
    setMessage(null);
    try {
      await onAccept(category);
      setMessage(done);
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Não deu certo.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <li className="flex flex-col gap-2 px-4 py-3 text-sm">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <span className="font-medium break-words">{title}</span>
        {amount && <span className="tabular-nums">{amount}</span>}
      </div>
      <p className="text-muted">{detail}</p>
      {!hidden && (
        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label={`Categoria para ${title}`}
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            className={`${FIELD} w-auto`}
          >
            <option value="">Escolha a categoria</option>
            {categories.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
          <button
            type="button"
            disabled={busy}
            onClick={() => void accept()}
            aria-label={`${action}: ${title}`}
            className={PRIMARY}
          >
            {action}
          </button>
        </div>
      )}
      <p role="status" className="text-muted empty:hidden">
        {message ?? ""}
      </p>
    </li>
  );
}
