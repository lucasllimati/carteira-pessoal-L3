"use client";

import { useCallback, useId, useState } from "react";

import { LoadError } from "@/components/load-error";
import { FIELD, LABEL, PRIMARY } from "@/components/trade-form";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import {
  allocationNote,
  groupStatusText,
  MAX_GROUP_NAME,
  MAX_GROUPS,
  otherGroupOf,
  parseGroupForm,
  percentLabel,
  trimPercent,
} from "@/lib/budget-groups";
import { progressPercent } from "@/lib/decimal";
import type { FinanceCategory } from "@/lib/finance";
import { formatMoney, formatShare } from "@/lib/format";

const BAR: Record<api.BudgetStatus, string> = {
  ok: "var(--gain)",
  warn: "var(--warn-ink)",
  over: "var(--loss)",
  none: "var(--cat-other)",
};

/**
 * Grupos do orçamento por % da receita do mês (estilo AUVP): a pessoa cria os grupos, a
 * porcentagem de cada um e as categorias de gasto; a meta em reais é essa % da receita real
 * do mês (sem transferências). O app não sugere porcentagem nenhuma.
 */
export function BudgetGroups({
  month,
  categories,
  hidden,
}: {
  month: string;
  categories: FinanceCategory[];
  hidden: boolean;
}) {
  const load = useCallback(() => api.getBudgetGroups(month), [month]);
  const resource = useResource(load);
  const [editing, setEditing] = useState<string | "new" | null>(null);

  if (resource.state.kind === "loading") {
    return (
      <div role="status" className="bg-surface h-32 animate-pulse rounded-2xl">
        <span className="sr-only">Carregando os grupos do orçamento…</span>
      </div>
    );
  }
  if (resource.state.kind === "error") {
    return <LoadError message={resource.state.message} onRetry={resource.reload} />;
  }
  return (
    <GroupsView
      data={resource.state.data}
      categories={categories}
      hidden={hidden}
      editing={editing}
      onEdit={setEditing}
      onSaved={async () => {
        setEditing(null);
        await resource.reload();
      }}
    />
  );
}

export function GroupsView({
  data,
  categories,
  hidden,
  editing,
  onEdit,
  onSaved,
}: {
  data: api.MonthBudgetGroups;
  categories: FinanceCategory[];
  hidden: boolean;
  editing: string | "new" | null;
  onEdit: (next: string | "new" | null) => void;
  onSaved: () => Promise<void>;
}) {
  const names = new Map(categories.map((c) => [c.id, c.name]));
  // Só categoria de gasto que entra nos totais; as neutras (ex.: investimentos) ficam de fora.
  const choices = categories.filter((c) => c.kind === "expense" && !c.neutral);
  const note = data.groups.length > 0 ? allocationNote(data.allocated) : null;
  const noIncome = Number(data.income) === 0;

  return (
    <section aria-labelledby="grupos-orcamento" className="flex flex-col gap-3">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <h2 id="grupos-orcamento" className="font-display text-lg font-semibold">
          Grupos pela receita do mês
        </h2>
        {editing !== "new" && data.groups.length < MAX_GROUPS && (
          <button
            type="button"
            onClick={() => onEdit("new")}
            aria-expanded={false}
            className="text-brand font-medium hover:underline"
          >
            Novo grupo
          </button>
        )}
      </div>
      <p className="text-muted text-sm">
        Você escolhe os grupos, a porcentagem da receita de cada um e as categorias. A meta em reais
        é essa porcentagem da receita que entrou no mês.
      </p>

      <dl className="grid gap-3 sm:grid-cols-3">
        <div className="bg-surface rounded-2xl p-4">
          <dt className="text-muted text-sm">Receita do mês</dt>
          <dd className="text-xl font-semibold tabular-nums">
            {formatMoney(data.income, "BRL", hidden)}
          </dd>
        </div>
        <div className="bg-surface rounded-2xl p-4">
          <dt className="text-muted text-sm">Soma dos grupos</dt>
          <dd className="text-xl font-semibold tabular-nums">{percentLabel(data.allocated)}</dd>
        </div>
        <div className="bg-surface rounded-2xl p-4">
          <dt className="text-muted text-sm">Gasto fora dos grupos</dt>
          <dd className="text-xl font-semibold tabular-nums">
            {formatMoney(data.ungrouped, "BRL", hidden)}
          </dd>
        </div>
      </dl>

      {note && (
        <p
          role="status"
          className={`text-sm ${note.tone === "warn" ? "text-loss font-medium" : "text-muted"}`}
        >
          {note.text}
        </p>
      )}
      {noIncome && data.groups.length > 0 && (
        <p className="text-muted text-sm">
          Ainda não entrou receita neste mês: a meta de cada grupo aparece quando entrar.
        </p>
      )}

      {data.groups.length === 0 && editing !== "new" ? (
        <p className="text-muted text-sm">
          Nenhum grupo ainda. Crie o primeiro (por exemplo, &ldquo;Essenciais&rdquo; com a
          porcentagem que você quer reservar) e escolha as categorias dele.
        </p>
      ) : (
        data.groups.length > 0 && (
          <ul className="bg-surface divide-line divide-y rounded-2xl">
            {data.groups.map((group) => (
              <GroupLine
                key={group.id}
                group={group}
                data={data}
                names={names}
                choices={choices}
                hidden={hidden}
                open={editing === group.id}
                onToggle={() => onEdit(editing === group.id ? null : group.id)}
                onSaved={onSaved}
              />
            ))}
          </ul>
        )
      )}

      {editing === "new" && (
        <GroupForm
          group={null}
          groups={data.groups}
          choices={choices}
          onSaved={onSaved}
          onCancel={() => onEdit(null)}
        />
      )}
    </section>
  );
}

function GroupLine({
  group,
  data,
  names,
  choices,
  hidden,
  open,
  onToggle,
  onSaved,
}: {
  group: api.BudgetGroupLine;
  data: api.MonthBudgetGroups;
  names: Map<string, string>;
  choices: FinanceCategory[];
  hidden: boolean;
  open: boolean;
  onToggle: () => void;
  onSaved: () => Promise<void>;
}) {
  const status = groupStatusText(group);
  const members = group.category_ids.map((id) => names.get(id)).filter((n) => n !== undefined);
  return (
    <li className="flex flex-col gap-2 px-4 py-3">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <span className="font-medium">
          {group.name}
          <span className="text-muted text-xs"> · {percentLabel(group.percent)} da receita</span>
        </span>
        <span className="text-sm tabular-nums">
          {formatMoney(group.spent, "BRL", hidden)}
          {group.target !== null && <> de {formatMoney(group.target, "BRL", hidden)}</>}
        </span>
      </div>
      {group.target !== null && (
        <div
          role="progressbar"
          aria-label={`${group.name}: quanto da meta do grupo já foi gasto`}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={hidden ? undefined : Math.min(Number(group.pct_used ?? 0), 100)}
          aria-valuetext={
            hidden ? "oculto" : `${formatShare(group.pct_used ?? "0")}, ${status.label}`
          }
          className="bg-mist h-2 overflow-hidden rounded-full"
        >
          {!hidden && (
            <span
              className="block h-full rounded-full"
              style={{
                width: `${progressPercent(group.spent, group.target)}%`,
                background: BAR[group.status],
              }}
            />
          )}
        </div>
      )}
      <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
        <span className={group.status === "over" && !hidden ? "text-loss font-medium" : ""}>
          {hidden ? "Situação oculta" : status.label}
          {!hidden && status.verb && status.amount && (
            <span className="text-muted">
              {" "}
              · {status.verb} {formatMoney(status.amount, "BRL", hidden)}
            </span>
          )}
        </span>
        <button
          type="button"
          onClick={onToggle}
          aria-expanded={open}
          className="text-brand font-medium hover:underline"
        >
          Ajustar
        </button>
      </div>
      <p className="text-muted text-sm">
        {members.length > 0 ? `Categorias: ${members.join(", ")}.` : "Nenhuma categoria ainda."}
      </p>
      {open && (
        <GroupForm
          group={group}
          groups={data.groups}
          choices={choices}
          onSaved={onSaved}
          onCancel={onToggle}
        />
      )}
    </li>
  );
}

function GroupForm({
  group,
  groups,
  choices,
  onSaved,
  onCancel,
}: {
  group: api.BudgetGroupLine | null;
  groups: api.BudgetGroupLine[];
  choices: FinanceCategory[];
  onSaved: () => Promise<void>;
  onCancel: () => void;
}) {
  const id = useId();
  const [name, setName] = useState(group?.name ?? "");
  const [percent, setPercent] = useState(group ? trimPercent(group.percent) : "");
  const [chosen, setChosen] = useState<Set<string>>(new Set(group?.category_ids ?? []));
  const [message, setMessage] = useState<{
    field: "name" | "percent" | "form";
    text: string;
  } | null>(null);
  const [busy, setBusy] = useState(false);

  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    setMessage(null);
    try {
      await action();
      await onSaved();
    } catch (err) {
      setMessage({ field: "form", text: err instanceof Error ? err.message : "Não deu certo." });
    } finally {
      setBusy(false);
    }
  }

  function save(event: React.FormEvent) {
    event.preventDefault();
    const parsed = parseGroupForm(name, percent, chosen);
    if (!parsed.ok) {
      setMessage({ field: parsed.field, text: parsed.message });
      return;
    }
    void run(() =>
      group ? api.updateBudgetGroup(group.id, parsed.input) : api.createBudgetGroup(parsed.input),
    );
  }

  function toggle(categoryId: string) {
    const next = new Set(chosen);
    if (next.has(categoryId)) next.delete(categoryId);
    else next.add(categoryId);
    setChosen(next);
  }

  const errorId = `${id}-erro`;
  return (
    <form
      onSubmit={save}
      aria-label={group ? `Grupo ${group.name}` : "Novo grupo"}
      className="bg-mist flex flex-col gap-3 rounded-xl p-3"
      noValidate
    >
      <div className="flex flex-wrap items-end gap-3">
        <label className={LABEL}>
          Nome do grupo
          <input
            value={name}
            maxLength={MAX_GROUP_NAME}
            aria-invalid={message?.field === "name" ? true : undefined}
            aria-describedby={message ? errorId : undefined}
            onChange={(e) => setName(e.target.value)}
            className={`${FIELD} w-56`}
          />
        </label>
        <label className={LABEL}>
          Parte da receita (%)
          <input
            inputMode="decimal"
            value={percent}
            aria-invalid={message?.field === "percent" ? true : undefined}
            aria-describedby={message ? errorId : undefined}
            onChange={(e) => setPercent(e.target.value)}
            className={`${FIELD} w-28`}
          />
        </label>
      </div>

      <fieldset className="flex flex-col gap-1">
        <legend className="text-sm font-medium">Categorias do grupo</legend>
        {choices.length === 0 ? (
          <p className="text-muted text-sm">Nenhuma categoria de gasto cadastrada.</p>
        ) : (
          <ul className="grid gap-x-4 gap-y-1 sm:grid-cols-2">
            {choices.map((category) => {
              const elsewhere = otherGroupOf(groups, category.id, group?.id ?? null);
              return (
                <li key={category.id}>
                  <label className="flex items-baseline gap-2 text-sm">
                    <input
                      type="checkbox"
                      checked={chosen.has(category.id)}
                      onChange={() => toggle(category.id)}
                    />
                    <span>
                      {category.name}
                      {elsewhere && (
                        <span className="text-muted text-xs">
                          {" "}
                          · hoje em {elsewhere}
                          {chosen.has(category.id) ? " (sai de lá)" : ""}
                        </span>
                      )}
                    </span>
                  </label>
                </li>
              );
            })}
          </ul>
        )}
      </fieldset>

      <div className="flex flex-wrap items-center gap-3">
        <button type="submit" disabled={busy} className={PRIMARY}>
          Salvar
        </button>
        <button
          type="button"
          disabled={busy}
          onClick={onCancel}
          className="text-muted text-sm font-medium hover:underline"
        >
          Cancelar
        </button>
        {group && (
          <button
            type="button"
            disabled={busy}
            onClick={() => void run(() => api.deleteBudgetGroup(group.id))}
            className="text-loss text-sm font-medium hover:underline"
          >
            Apagar grupo
          </button>
        )}
      </div>
      <p id={errorId} role="alert" className="text-loss text-sm empty:hidden">
        {message?.text ?? ""}
      </p>
    </form>
  );
}
