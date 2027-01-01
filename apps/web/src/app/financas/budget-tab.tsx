"use client";

import { useCallback, useState } from "react";

import { MoneyInput } from "@/components/number-input";
import { LoadError } from "@/components/load-error";
import { FIELD, LABEL, PRIMARY } from "@/components/trade-form";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { progressPercent, sumMoney } from "@/lib/decimal";
import { spentInMonth } from "@/lib/budget-month";
import { usualSpending } from "@/lib/challenges";
import { budgetText, currentMonth, type FinanceCategory } from "@/lib/finance";
import { formatMoney, formatMonthLong, formatShare } from "@/lib/format";
import { DECIMAL_HINT, parseDecimalInput } from "@/lib/forms";
import { whenFree } from "@/lib/when-free";

import { BudgetGroups } from "./budget-groups";
import { BudgetMoves } from "./budget-moves";
import { MonthCards } from "./budget-month-cards";
import { MonthChallenges } from "./month-challenges";

const ORDER: Record<api.BudgetStatus, number> = { over: 0, warn: 1, ok: 2, none: 3 };
const BAR: Record<api.BudgetStatus, string> = {
  ok: "var(--gain)",
  warn: "var(--warn-ink)",
  over: "var(--loss)",
  none: "var(--cat-other)",
};

/**
 * Orçamento × gasto (Finanças F3): por categoria de gasto, orçado, gasto, quanto falta e a
 * situação em palavras (aviso a partir de 80%, estourado acima de 100%), as que estouraram
 * primeiro. O valor vale para todo mês ou só para o mês escolhido (exceção, ex.: dezembro
 * com mais Presentes). Categorias com gasto e sem orçamento aparecem à parte. Em reais.
 */
export function BudgetTab({
  month,
  categories,
  hidden,
}: {
  month: string;
  categories: FinanceCategory[];
  hidden: boolean;
}) {
  const load = useCallback(() => api.getMonthBudget(month), [month]);
  const budget = useResource(load);
  const loadGroups = useCallback(() => api.getBudgetGroups(month), [month]);
  const groups = useResource(loadGroups);
  const loadHistory = useCallback(() => whenFree(() => api.getSpendingHistory(month)), [month]);
  // Só para sugerir um valor: sem ele, a tela funciona igual.
  const history = useResource(loadHistory);
  const [editing, setEditing] = useState<string | null>(null);
  const names = new Map(categories.map((c) => [c.id, c.name]));

  if (budget.state.kind === "loading") {
    return (
      <div role="status" className="bg-surface h-[85svh] animate-pulse rounded-2xl">
        <span className="sr-only">Carregando o orçamento…</span>
      </div>
    );
  }
  if (budget.state.kind === "error") {
    return <LoadError message={budget.state.message} onRetry={budget.reload} />;
  }
  const data = budget.state.data;
  const usual =
    history.state.kind === "ready"
      ? usualSpending(history.state.data, month)
      : new Map<string, string>();
  const label = (id: string) => names.get(id) ?? "Categoria";
  // Com os valores ocultos, por nome: a ordem (estouradas primeiro) contaria a situação.
  const planned = data.lines
    .filter((l) => l.budget !== null)
    .sort((a, b) =>
      hidden
        ? label(a.category_id).localeCompare(label(b.category_id), "pt-BR")
        : ORDER[a.status] - ORDER[b.status] || Number(b.pct_used) - Number(a.pct_used),
    );
  const unplanned = data.lines.filter((l) => l.budget === null);
  const free = categories.filter(
    (c) => c.kind === "expense" && !data.lines.some((l) => l.category_id === c.id),
  );
  const saved = async () => {
    setEditing(null);
    api.financeChanged(); // o selo do menu relê
    await budget.reload();
  };

  return (
    <div className="flex flex-col gap-6">
      {groups.state.kind === "ready" ? (
        <MonthCards
          income={groups.state.data.income}
          spent={spentInMonth(data.lines)}
          hidden={hidden}
          current={month === currentMonth()}
        />
      ) : (
        groups.state.kind === "loading" && (
          <div role="status" className="bg-surface h-24 animate-pulse rounded-2xl">
            <span className="sr-only">Carregando o mês…</span>
          </div>
        )
      )}

      <BudgetGroups resource={groups} categories={categories} hidden={hidden} />

      {planned.length > 0 && (
        <dl className="grid gap-3 sm:grid-cols-3">
          <div className="bg-surface rounded-2xl p-4">
            <dt className="text-muted text-sm">Orçado no mês</dt>
            <dd className="text-xl font-semibold tabular-nums">
              {formatMoney(data.total_budget, "BRL", hidden)}
            </dd>
          </div>
          <div className="bg-surface rounded-2xl p-4">
            <dt className="text-muted text-sm">Gasto nas categorias orçadas</dt>
            <dd className="text-xl font-semibold tabular-nums">
              {formatMoney(data.total_spent, "BRL", hidden)}
            </dd>
          </div>
          <div className="bg-surface rounded-2xl p-4">
            <dt className="text-muted text-sm">Estouradas</dt>
            <dd className="text-xl font-semibold tabular-nums">
              {hidden
                ? "•••••"
                : `${planned.filter((l) => l.status === "over").length} de ${planned.length}`}
            </dd>
          </div>
        </dl>
      )}

      <BudgetMoves month={month} lines={data.lines} names={names} hidden={hidden} onSaved={saved} />

      <MonthChallenges
        month={month}
        lines={data.lines}
        categories={categories}
        hidden={hidden}
        onChanged={saved}
      />

      <section aria-labelledby="orcamento-lista" className="flex flex-col gap-3">
        <h2 id="orcamento-lista" className="font-display text-lg font-semibold">
          Categorias com orçamento
        </h2>
        {planned.length === 0 ? (
          <p className="text-muted text-sm">
            Nenhum orçamento ainda. Escolha uma categoria abaixo e defina quanto pode gastar por
            mês.
          </p>
        ) : (
          <ul className="bg-surface divide-line divide-y rounded-2xl">
            {planned.map((line) => {
              const text = budgetText(line);
              const name = names.get(line.category_id) ?? "Categoria";
              return (
                <li key={line.category_id} className="flex flex-col gap-2 px-4 py-3">
                  <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
                    <span className="font-medium">
                      {name}
                      {line.month_only && (
                        <span className="text-muted text-xs">
                          {" "}
                          · só em {formatMonthLong(month)}
                        </span>
                      )}
                    </span>
                    <span className="text-sm tabular-nums">
                      {formatMoney(line.spent, "BRL", hidden)} de{" "}
                      {formatMoney(line.budget ?? "0.00", "BRL", hidden)}
                      {line.carried !== "0.00" && (
                        <span className="text-muted">
                          {" "}
                          + {formatMoney(line.carried, "BRL", hidden)} que sobrou antes
                        </span>
                      )}
                    </span>
                  </div>
                  <div
                    role="progressbar"
                    aria-label={`${name}: quanto do orçamento já foi gasto`}
                    aria-valuemin={0}
                    aria-valuemax={100}
                    aria-valuenow={hidden ? undefined : Math.min(Number(line.pct_used ?? 0), 100)}
                    aria-valuetext={
                      hidden ? "oculto" : `${formatShare(line.pct_used ?? "0")}, ${text.label}`
                    }
                    className="bg-mist h-2 overflow-hidden rounded-full"
                  >
                    {!hidden && (
                      <span
                        className="block h-full rounded-full"
                        style={{
                          width: `${line.budget ? progressPercent(line.spent, sumMoney([line.budget, line.carried])) : 0}%`,
                          background: BAR[line.status],
                        }}
                      />
                    )}
                  </div>
                  <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
                    <span
                      className={line.status === "over" && !hidden ? "text-loss font-medium" : ""}
                    >
                      {hidden ? "Situação oculta" : text.label}
                      {text.verb && text.amount && (
                        <span className="text-muted">
                          {" "}
                          · {text.verb} {formatMoney(text.amount, "BRL", hidden)}
                        </span>
                      )}
                    </span>
                    <EditButton
                      label="Ajustar"
                      open={editing === line.category_id}
                      hidden={hidden}
                      onToggle={() =>
                        setEditing(editing === line.category_id ? null : line.category_id)
                      }
                    />
                  </div>
                  {editing === line.category_id && (
                    <BudgetForm
                      categoryId={line.category_id}
                      name={name}
                      month={month}
                      current={line}
                      onSaved={saved}
                    />
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </section>

      {unplanned.length > 0 && (
        <section aria-labelledby="sem-orcamento" className="flex flex-col gap-3">
          <h2 id="sem-orcamento" className="font-display text-lg font-semibold">
            Sem orçamento
          </h2>
          <p className="text-muted text-sm">Gastaram neste mês e não têm um valor definido.</p>
          <ul className="bg-surface divide-line divide-y rounded-2xl">
            {unplanned.map((line) => (
              <li key={line.category_id} className="flex flex-col gap-2 px-4 py-3">
                <div className="grid grid-cols-[1fr_auto] items-center gap-x-4 gap-y-1 text-sm sm:grid-cols-[1fr_auto_9rem]">
                  <span className="min-w-0 break-words">
                    <span className="font-medium">
                      {names.get(line.category_id) ?? "Categoria"}
                    </span>
                    {usual.has(line.category_id) && (
                      <span className="text-muted block">
                        costuma gastar{" "}
                        {formatMoney(usual.get(line.category_id) ?? "", "BRL", hidden)} por mês
                      </span>
                    )}
                  </span>
                  <span className="text-right tabular-nums">
                    {formatMoney(line.spent, "BRL", hidden)}
                  </span>
                  <EditButton
                    label="Definir orçamento"
                    open={editing === line.category_id}
                    hidden={hidden}
                    onToggle={() =>
                      setEditing(editing === line.category_id ? null : line.category_id)
                    }
                  />
                </div>
                {editing === line.category_id && (
                  <BudgetForm
                    categoryId={line.category_id}
                    name={names.get(line.category_id) ?? "Categoria"}
                    month={month}
                    current={null}
                    suggested={usual.get(line.category_id)}
                    onSaved={saved}
                  />
                )}
              </li>
            ))}
          </ul>
        </section>
      )}

      {free.length > 0 && !hidden && <NewBudget categories={free} month={month} onSaved={saved} />}
    </div>
  );
}

function EditButton({
  label,
  open,
  hidden,
  onToggle,
}: {
  label: string;
  open: boolean;
  hidden: boolean;
  onToggle: () => void;
}) {
  // Oculto, não edita: o formulário viria preenchido com o valor.
  if (hidden) return <span className="text-muted text-xs">Mostre os valores para editar</span>;
  return (
    <button
      type="button"
      onClick={onToggle}
      aria-expanded={open}
      className="text-brand font-medium hover:underline"
    >
      {label}
    </button>
  );
}

function BudgetForm({
  categoryId,
  name,
  month,
  current,
  suggested,
  onSaved,
}: {
  categoryId: string;
  name: string;
  month: string;
  current: api.BudgetLine | null;
  /** O gasto de costume: o ponto de partida de um orçamento novo. */
  suggested?: string;
  onSaved: () => Promise<void>;
}) {
  const [amount, setAmount] = useState((current?.budget ?? suggested ?? "").replace(".", ","));
  const [onlyThisMonth, setOnlyThisMonth] = useState(current?.month_only ?? false);
  const [carry, setCarry] = useState(current?.carries ?? false);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setMessage(null);
    try {
      await action();
      await onSaved();
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Não deu certo.");
    } finally {
      setBusy(false);
    }
  }

  function save(event: React.FormEvent) {
    event.preventDefault();
    const value = parseDecimalInput(amount, 2);
    if (value === null || value.startsWith("-") || /^0(\.0+)?$/.test(value)) {
      setMessage(`Informe quanto pode gastar (${DECIMAL_HINT}).`);
      return;
    }
    void run(() =>
      onlyThisMonth
        ? api.setBudget(categoryId, value, month)
        : api.setBudget(categoryId, value, null, carry),
    );
  }

  return (
    <form
      onSubmit={save}
      aria-label={`Orçamento de ${name}`}
      className="bg-mist flex flex-wrap items-end gap-3 rounded-xl p-3"
      noValidate
    >
      <label className={LABEL}>
        {onlyThisMonth ? `Em ${formatMonthLong(month)} (R$)` : "Por mês (R$)"}
        <MoneyInput
          value={amount}
          aria-invalid={message ? true : undefined}
          aria-describedby={message ? `orc-erro-${categoryId}` : undefined}
          onChange={(e) => setAmount(e.target.value)}
          className={`${FIELD} w-36`}
        />
      </label>
      <label className="flex min-h-11 items-center gap-2 text-sm">
        <input
          type="checkbox"
          checked={onlyThisMonth}
          onChange={(e) => setOnlyThisMonth(e.target.checked)}
        />
        Só em {formatMonthLong(month)}
      </label>
      {!onlyThisMonth && (
        <label className="flex min-h-11 items-center gap-2 text-sm">
          <input type="checkbox" checked={carry} onChange={(e) => setCarry(e.target.checked)} />A
          sobra passa para o mês seguinte
        </label>
      )}
      <button type="submit" disabled={busy} className={PRIMARY}>
        Salvar
      </button>
      {current?.budget && (
        <button
          type="button"
          disabled={busy}
          onClick={() =>
            void run(() => api.deleteBudget(categoryId, current.month_only ? month : null))
          }
          className="text-loss text-sm font-medium hover:underline"
        >
          {current.month_only ? "Remover o valor deste mês" : "Remover orçamento"}
        </button>
      )}
      <p
        id={`orc-erro-${categoryId}`}
        role="alert"
        className="text-loss basis-full text-sm empty:hidden"
      >
        {message ?? ""}
      </p>
    </form>
  );
}

function NewBudget({
  categories,
  month,
  onSaved,
}: {
  categories: FinanceCategory[];
  month: string;
  onSaved: () => Promise<void>;
}) {
  const [chosen, setChosen] = useState(categories[0]?.id ?? "");
  const category = categories.find((c) => c.id === chosen) ?? categories[0];
  if (!category) return null;
  return (
    <section aria-labelledby="novo-orcamento" className="flex flex-col gap-3">
      <h2 id="novo-orcamento" className="font-display text-lg font-semibold">
        Novo orçamento
      </h2>
      <label className={`${LABEL} max-w-xs`}>
        Categoria
        <select value={category.id} onChange={(e) => setChosen(e.target.value)} className={FIELD}>
          {categories.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>
      </label>
      <BudgetForm
        key={category.id}
        categoryId={category.id}
        name={category.name}
        month={month}
        current={null}
        onSaved={onSaved}
      />
    </section>
  );
}
