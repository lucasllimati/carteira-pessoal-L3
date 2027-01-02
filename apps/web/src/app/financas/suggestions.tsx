"use client";

import { useId, useState } from "react";

import { BTN_SECONDARY } from "@/components/ui";
import { FIELD, PRIMARY } from "@/components/trade-form";
import * as api from "@/lib/api";
import { recurrenceText, suggestionName, type FinanceCategory } from "@/lib/finance";
import { formatMoney, formatMonthLong } from "@/lib/format";
import { count } from "@/lib/plural";
import { readySuggestions, recurringFromSuggestion, suggestionHint } from "@/lib/recurring";

/**
 * Sugestões pelo histórico (Finanças): nada é gravado sem a pessoa aceitar. Cada linha
 * traz a categoria sugerida num seletor (dá para trocar antes) e os botões que criam o
 * recorrente (o dia e a conta da cobrança mais recente; some se a conta está arquivada) e
 * a previsão, ou a regra. Com os valores ocultos, os valores somem e não dá para aceitar
 * (o resto de Finanças também não grava oculto).
 */
export function RecurringSuggestions({
  items,
  categories,
  accounts,
  hidden,
  onAccepted,
}: {
  items: api.RecurringSuggestion[];
  categories: FinanceCategory[];
  accounts: api.FinanceAccount[];
  hidden: boolean;
  /** Recebe o aviso do que foi criado (a linha sai da lista quando a sugestão é coberta). */
  onAccepted: (message: string) => Promise<void>;
}) {
  const expense = categories.filter((c) => c.kind === "expense");
  if (items.length === 0 || expense.length === 0) return null;
  // Conta arquivada não serve para lançar: a sugestão velha de uma conta que acabou de ser
  // arquivada também não oferece o recorrente.
  const accountNames = new Map(accounts.filter((a) => !a.archived).map((a) => [a.id, a.name]));
  return (
    <section aria-labelledby="gastos-que-voltam" className="flex flex-col gap-3">
      <div>
        <h2 id="gastos-que-voltam" className="font-display text-lg font-semibold">
          Gastos que voltam
        </h2>
        <p className="text-muted text-sm">
          Encontrados no seu histórico: o mesmo gasto a intervalos iguais, com valores parecidos.
          Assinaturas esquecidas costumam aparecer aqui. Crie um recorrente para confirmar o
          lançamento todo mês, ou adicione como previsão o que continua.
        </p>
      </div>
      {!hidden && (
        <AcceptAll
          bodies={readySuggestions(
            items,
            new Set(accountNames.keys()),
            new Set(expense.map((c) => c.id)),
          )}
          onAccepted={onAccepted}
        />
      )}
      <ul className="bg-surface divide-line divide-y rounded-2xl">
        {items.map((item) => {
          const account = item.account_id === null ? undefined : accountNames.get(item.account_id);
          return (
            <SuggestionRow
              key={item.pattern}
              title={suggestionName(item.pattern)}
              detail={`${recurrenceText({ start: item.next, every_months: item.every_months, end: null })} · último em ${formatMonthLong(item.last)} · ${item.count} vezes`}
              amount={formatMoney(item.amount, "BRL", hidden)}
              categories={expense}
              suggested={item.category_id}
              hidden={hidden}
              actions={recurringSuggestionActions(item, account, onAccepted)}
              note={
                account === undefined
                  ? "Para criar um recorrente, a conta da última cobrança precisa estar ativa."
                  : undefined
              }
            />
          );
        })}
      </ul>
    </section>
  );
}

/** Todos os que já têm conta e categoria, de uma vez, com os nomes à vista antes do clique. */
function AcceptAll({
  bodies,
  onAccepted,
}: {
  bodies: api.RecurringInput[];
  onAccepted: (message: string) => Promise<void>;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (bodies.length < 2) return null;

  async function acceptAll() {
    setBusy(true);
    setError(null);
    let created = 0;
    try {
      for (const body of bodies) {
        await api.createRecurring(body);
        created += 1;
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu certo.");
    }
    // O criado sai das sugestões mesmo se um falhar no meio: tentar de novo não repete.
    if (created > 0)
      await onAccepted(`${count(created, "recorrente criado", "recorrentes criados")}.`);
    setBusy(false);
  }

  return (
    <div className="bg-mist flex flex-wrap items-center justify-between gap-3 rounded-2xl p-4 text-sm">
      <p className="min-w-0 flex-1 basis-64">
        <strong className="font-semibold">Prontos para criar:</strong>{" "}
        {bodies.map((body) => body.description).join(", ")}. Dá para editar ou apagar depois.
      </p>
      <button type="button" disabled={busy} onClick={() => void acceptAll()} className={PRIMARY}>
        {busy ? "Criando…" : `Criar os ${bodies.length} de uma vez`}
      </button>
      {error && (
        <p role="alert" className="text-loss w-full">
          {error}
        </p>
      )}
    </div>
  );
}

/**
 * Os botões de um gasto que volta: "Criar recorrente" (só com uma conta ativa para lançar;
 * o botão principal, porque o recorrente manda no gasto fixo) e "Adicionar previsão".
 * `onAccepted` recebe o aviso do que foi criado.
 */
export function recurringSuggestionActions(
  item: api.RecurringSuggestion,
  accountName: string | undefined,
  onAccepted: (message: string) => Promise<void>,
): RowAction[] {
  const actions: RowAction[] = [];
  if (accountName !== undefined) {
    actions.push({
      label: "Criar recorrente",
      done: "Recorrente criado.",
      hint: suggestionHint(item, accountName),
      run: async (category) => {
        const body = recurringFromSuggestion(item, category);
        if (body === null) return;
        await api.createRecurring(body);
        await onAccepted(
          `Recorrente criado: começa em ${formatMonthLong(item.next)}. Você confirma cada mês em Lançamentos, em "Recorrentes do mês".`,
        );
      },
    });
  }
  actions.push({
    label: "Adicionar previsão",
    done: "Previsão adicionada.",
    run: async (category) => {
      await api.createForecast({
        name: suggestionName(item.pattern),
        category_id: category,
        amount: item.amount,
        start: item.next,
        every_months: item.every_months,
        end: null,
      });
      await onAccepted("Previsão adicionada.");
    },
  });
  return actions;
}

/** Quantos textos aparecem antes de "Ver os N textos". */
const TEXTS_SHOWN = 5;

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
  const [all, setAll] = useState(false);
  if (items.length === 0 || categories.length === 0) return null;
  const shown = all || items.length <= TEXTS_SHOWN + 1 ? items : items.slice(0, TEXTS_SHOWN);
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
        {shown.map((item) => (
          <SuggestionRow
            key={item.pattern}
            title={suggestionName(item.pattern)}
            detail={count(item.count, "lançamento")}
            amount={null}
            categories={categories}
            suggested={item.category_id}
            hidden={hidden}
            actions={[
              {
                label: "Criar regra",
                done: "Regra criada.",
                run: async (category) => {
                  const result = await api.createFinanceRule({
                    pattern: item.pattern,
                    category_id: category,
                    account_id: null,
                    min_amount: null,
                    max_amount: null,
                  });
                  await onAccepted(result.recategorized);
                },
              },
            ]}
          />
        ))}
      </ul>
      {shown.length < items.length && (
        <button
          type="button"
          onClick={() => setAll(true)}
          className={`${BTN_SECONDARY} self-start`}
        >
          Ver os {items.length} textos
        </button>
      )}
    </section>
  );
}

/** Um jeito de aceitar a sugestão; o primeiro da linha é o botão principal. */
export type RowAction = {
  label: string;
  /** O que a linha diz depois de aceitar (some com ela quando a sugestão é coberta). */
  done: string;
  /** Uma frase sobre o que o botão cria, ligada a ele por `aria-describedby`. */
  hint?: string;
  run: (category: string) => Promise<void>;
};

function SuggestionRow({
  title,
  detail,
  amount,
  categories,
  suggested,
  hidden,
  actions,
  note,
}: {
  title: string;
  detail: string;
  amount: string | null;
  categories: FinanceCategory[];
  suggested: string | null;
  hidden: boolean;
  actions: RowAction[];
  /** Por que um botão que se esperava não está na linha. */
  note?: string;
}) {
  const hintId = useId();
  // Só a categoria que está nas opções: uma saída que a pessoa pôs numa categoria de receita
  // (estorno) vem sem categoria, para ela escolher uma de gasto em vez de gravar às cegas.
  const [category, setCategory] = useState(
    suggested !== null && categories.some((c) => c.id === suggested) ? suggested : "",
  );
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function accept(action: RowAction) {
    if (!category) {
      setMessage("Escolha a categoria.");
      return;
    }
    setBusy(true);
    setMessage(null);
    try {
      await action.run(category);
      setMessage(action.done);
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
      {!hidden &&
        actions.map((a, index) =>
          a.hint ? (
            <p key={a.label} id={`${hintId}-${index}`} className="text-muted">
              {a.hint}
            </p>
          ) : null,
        )}
      {!hidden && note && <p className="text-muted">{note}</p>}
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
          {actions.map((action, index) => (
            <button
              key={action.label}
              type="button"
              disabled={busy}
              onClick={() => void accept(action)}
              aria-label={`${action.label}: ${title}`}
              aria-describedby={action.hint ? `${hintId}-${index}` : undefined}
              className={index === 0 ? PRIMARY : BTN_SECONDARY}
            >
              {action.label}
            </button>
          ))}
        </div>
      )}
      <p role="status" className="text-muted empty:hidden">
        {message ?? ""}
      </p>
    </li>
  );
}
