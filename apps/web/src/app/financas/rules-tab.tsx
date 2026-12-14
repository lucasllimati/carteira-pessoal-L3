"use client";

import { useState } from "react";

import { LoadError } from "@/components/load-error";
import { FIELD, LABEL, PRIMARY } from "@/components/trade-form";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { filterRules, ruleRangeText, type FinanceCategory } from "@/lib/finance";
import { formatDate, formatMoney } from "@/lib/format";
import { DECIMAL_HINT, parseDecimalInput } from "@/lib/forms";
import { count, pick } from "@/lib/plural";

import { RuleSuggestions } from "./suggestions";

const QUIET = "text-muted hover:bg-mist rounded-full px-3 py-1 text-sm font-medium";

/**
 * Regras de categoria (Finanças F3c): "descrição contém X" leva à categoria Y, só numa
 * conta e numa faixa de valor quando quiser. Cria, ajusta, apaga e testa antes de gravar
 * (em quantos lançamentos casa, quantos mudam, quantos ficam por escolha à mão). As
 * regras do "Aplicar a parecidos" aparecem aqui também. Com os valores ocultos, a faixa
 * some e não edita (o formulário traria os valores).
 */
export function RulesTab({
  accounts,
  categories,
  hidden,
  onChanged,
  suggested,
  onSuggestionsChanged,
}: {
  accounts: api.FinanceAccount[];
  categories: FinanceCategory[];
  hidden: boolean;
  onChanged: () => Promise<void>;
  /** Textos repetidos sem regra (carregados uma vez em Finanças). */
  suggested: api.RuleSuggestion[];
  onSuggestionsChanged: () => Promise<void>;
}) {
  const rules = useResource(api.listFinanceRules);
  const [editing, setEditing] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const names = new Map(categories.map((c) => [c.id, c.name]));
  const accountOf = new Map(accounts.map((a) => [a.id, a]));

  const saved = async (text: string) => {
    setEditing(null);
    setMessage(text);
    await Promise.all([rules.reload(), onChanged()]);
  };

  return (
    <div className="flex flex-col gap-6">
      <div className="text-muted max-w-prose text-sm">
        <p>
          Uma regra põe na categoria todo lançamento cuja descrição contém o texto. Quando duas
          casam, vale a mais específica: a de uma conta antes da que vale para todas, o texto mais
          longo antes do mais curto e, no empate, a mais nova. A categoria que você escolheu à mão
          num lançamento nunca muda.
        </p>
      </div>

      {!hidden && (
        <section aria-labelledby="nova-regra" className="flex flex-col gap-3">
          <div className="flex items-center justify-between gap-3">
            <h2 id="nova-regra" className="font-display text-lg font-semibold">
              Nova regra
            </h2>
            {editing !== "new" && (
              <button type="button" className={PRIMARY} onClick={() => setEditing("new")}>
                Criar regra
              </button>
            )}
          </div>
          {editing === "new" && (
            <RuleForm
              current={null}
              accounts={accounts}
              categories={categories}
              hidden={hidden}
              onCancel={() => setEditing(null)}
              onSaved={saved}
            />
          )}
        </section>
      )}

      <RuleSuggestions
        items={suggested}
        categories={categories}
        hidden={hidden}
        onAccepted={async (recategorized) => {
          await saved(
            `Regra criada: ${count(recategorized, "lançamento mudou", "lançamentos mudaram")} de categoria.`,
          );
          await onSuggestionsChanged();
        }}
      />

      <section aria-labelledby="regras-lista" className="flex flex-col gap-3">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <h2 id="regras-lista" className="font-display text-lg font-semibold">
            Suas regras
          </h2>
          <label className={`${LABEL} w-full sm:w-64`}>
            Filtrar
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Texto ou categoria"
              className={FIELD}
            />
          </label>
        </div>
        {rules.state.kind === "loading" && (
          <div role="status" className="bg-surface h-24 animate-pulse rounded-2xl">
            <span className="sr-only">Carregando as regras…</span>
          </div>
        )}
        {rules.state.kind === "error" && (
          <LoadError message={rules.state.message} onRetry={rules.reload} />
        )}
        {rules.state.kind === "ready" &&
          (rules.state.data.length === 0 ? (
            <p className="text-muted text-sm">
              Nenhuma regra ainda. Crie uma aqui ou use &quot;Aplicar a parecidos&quot; ao escolher
              a categoria de um lançamento.
            </p>
          ) : (
            <RuleList
              rules={filterRules(rules.state.data, query, names)}
              total={rules.state.data.length}
              editing={editing}
              setEditing={setEditing}
              names={names}
              accountOf={accountOf}
              accounts={accounts}
              categories={categories}
              hidden={hidden}
              onSaved={saved}
            />
          ))}
        <p role="status" className="text-muted text-sm empty:hidden">
          {message ?? ""}
        </p>
      </section>
    </div>
  );
}

function RuleList({
  rules,
  total,
  editing,
  setEditing,
  names,
  accountOf,
  accounts,
  categories,
  hidden,
  onSaved,
}: {
  rules: api.FinanceRule[];
  total: number;
  editing: string | null;
  setEditing: (id: string | null) => void;
  names: Map<string, string>;
  accountOf: Map<string, api.FinanceAccount>;
  accounts: api.FinanceAccount[];
  categories: FinanceCategory[];
  hidden: boolean;
  onSaved: (text: string) => Promise<void>;
}) {
  if (rules.length === 0) {
    return <p className="text-muted text-sm">Nenhuma das {total} regras tem esse texto.</p>;
  }
  return (
    <ul className="bg-surface divide-line divide-y rounded-2xl">
      {rules.map((rule) => {
        const account = rule.account_id ? accountOf.get(rule.account_id) : undefined;
        const range = ruleRangeText(
          rule.min_amount,
          rule.max_amount,
          account?.currency ?? "BRL",
          hidden,
        );
        return (
          <li key={rule.id} className="flex flex-col gap-2 px-4 py-3 text-sm">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="min-w-0 break-words">
                contém <span className="font-semibold">{rule.pattern}</span> →{" "}
                {names.get(rule.category_id) ?? "categoria apagada"}
              </span>
              {hidden ? (
                <span className="text-muted text-xs">Mostre os valores para editar</span>
              ) : (
                <button
                  type="button"
                  className={QUIET}
                  aria-expanded={editing === rule.id}
                  aria-label={`Ajustar a regra ${rule.pattern}`}
                  onClick={() => setEditing(editing === rule.id ? null : rule.id)}
                >
                  Ajustar
                </button>
              )}
            </div>
            {(account || range) && (
              <p className="text-muted">
                {account ? `só em ${account.name}` : "em todas as contas"}
                {range ? ` · ${range}` : ""}
              </p>
            )}
            {editing === rule.id && !hidden && (
              <RuleForm
                current={rule}
                accounts={accounts}
                categories={categories}
                hidden={hidden}
                onCancel={() => setEditing(null)}
                onSaved={onSaved}
              />
            )}
          </li>
        );
      })}
    </ul>
  );
}

function RuleForm({
  current,
  accounts,
  categories,
  hidden,
  onCancel,
  onSaved,
}: {
  current: api.FinanceRule | null;
  accounts: api.FinanceAccount[];
  categories: FinanceCategory[];
  hidden: boolean;
  onCancel: () => void;
  onSaved: (text: string) => Promise<void>;
}) {
  const expense = categories.filter((c) => c.kind === "expense");
  const income = categories.filter((c) => c.kind === "income");
  const [pattern, setPattern] = useState(current?.pattern ?? "");
  const [category, setCategory] = useState(current?.category_id ?? expense[0]?.id ?? "");
  const [account, setAccount] = useState(current?.account_id ?? "");
  const [min, setMin] = useState(current?.min_amount?.replace(".", ",") ?? "");
  const [max, setMax] = useState(current?.max_amount?.replace(".", ",") ?? "");
  const [preview, setPreview] = useState<api.FinanceRulePreview | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const names = new Map(categories.map((c) => [c.id, c.name]));
  const prefix = current ? `regra-${current.id}` : "regra-nova";
  const title = current ? `Regra ${current.pattern}` : "Nova regra";

  // Valida e monta o corpo; com erro, mostra a mensagem e devolve null.
  function input(): api.FinanceRuleInput | null {
    if (pattern.trim().length < 3) {
      setMessage("Escreva pelo menos 3 letras do texto da descrição.");
      return null;
    }
    const low = min.trim() ? parseDecimalInput(min, 2) : null;
    const high = max.trim() ? parseDecimalInput(max, 2) : null;
    if (
      (min.trim() && (low === null || low.startsWith("-"))) ||
      (max.trim() && (high === null || high.startsWith("-")))
    ) {
      setMessage(`Faixa de valor: números positivos (${DECIMAL_HINT}).`);
      return null;
    }
    return {
      pattern: pattern.trim(),
      category_id: category,
      account_id: account || null,
      min_amount: low,
      max_amount: high,
    };
  }

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setMessage(null);
    try {
      await action();
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Não deu certo.");
    } finally {
      setBusy(false);
    }
  }

  function test() {
    const body = input();
    if (!body) return;
    void run(async () => setPreview(await api.previewFinanceRule(body, current?.id ?? null)));
  }

  function save(event: React.FormEvent) {
    event.preventDefault();
    const body = input();
    if (!body) return;
    void run(async () => {
      const result = current
        ? await api.updateFinanceRule(current.id, body)
        : await api.createFinanceRule(body);
      await onSaved(
        `${current ? "Regra ajustada" : "Regra criada"}: ${count(result.recategorized, "lançamento mudou", "lançamentos mudaram")} de categoria.`,
      );
    });
  }

  async function remove() {
    if (!current) return;
    await run(async () => {
      const result = await api.deleteFinanceRule(current.id);
      await onSaved(
        `Regra apagada: ${count(result.recategorized, "lançamento voltou", "lançamentos voltaram")} às outras regras ou ${pick(result.recategorized, "ficou", "ficaram")} sem categoria.`,
      );
    });
  }

  return (
    <form
      onSubmit={save}
      aria-label={title}
      className="bg-mist flex flex-col gap-3 rounded-xl p-3"
      noValidate
    >
      <div className="flex flex-wrap items-end gap-3">
        <label className={`${LABEL} min-w-48 flex-1`}>
          Descrição contém
          <input
            value={pattern}
            maxLength={60}
            onChange={(e) => {
              setPattern(e.target.value);
              setPreview(null);
            }}
            placeholder="Ex.: UBER TRIP, POSTO SHELL"
            className={FIELD}
          />
        </label>
        <label className={LABEL}>
          Categoria
          <select
            value={category}
            onChange={(e) => {
              setCategory(e.target.value);
              setPreview(null);
            }}
            className={FIELD}
          >
            <optgroup label="Gastos (pega saídas)">
              {expense.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </optgroup>
            <optgroup label="Receitas (pega entradas)">
              {income.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </optgroup>
          </select>
        </label>
        <label className={LABEL}>
          Conta
          <select
            value={account}
            onChange={(e) => {
              setAccount(e.target.value);
              setPreview(null);
            }}
            className={FIELD}
          >
            <option value="">Todas as contas</option>
            {accounts.map((a) => (
              <option key={a.id} value={a.id}>
                {a.name}
              </option>
            ))}
          </select>
        </label>
        <label className={LABEL}>
          Valor de (opcional)
          <input
            inputMode="decimal"
            value={min}
            onChange={(e) => {
              setMin(e.target.value);
              setPreview(null);
            }}
            className={`${FIELD} w-28`}
          />
        </label>
        <label className={LABEL}>
          até (opcional)
          <input
            inputMode="decimal"
            value={max}
            onChange={(e) => {
              setMax(e.target.value);
              setPreview(null);
            }}
            className={`${FIELD} w-28`}
          />
        </label>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <button type="submit" disabled={busy} className={PRIMARY}>
          {current ? "Salvar regra" : "Criar regra"}
        </button>
        <button type="button" disabled={busy} onClick={test} className={QUIET}>
          Testar
        </button>
        <button type="button" disabled={busy} onClick={onCancel} className={QUIET}>
          Cancelar
        </button>
        {current && (
          <button
            type="button"
            disabled={busy}
            onClick={() => void remove()}
            className="text-loss text-sm font-medium hover:underline"
          >
            Apagar regra
          </button>
        )}
      </div>
      <p id={`${prefix}-erro`} role="alert" className="text-loss text-sm empty:hidden">
        {message ?? ""}
      </p>
      {preview && (
        <div role="status" className="bg-surface flex flex-col gap-2 rounded-lg p-3 text-sm">
          <p>
            {preview.matched === 0
              ? "Não casa com nenhum lançamento por enquanto: vale para os próximos."
              : `Casa com ${count(preview.matched, "lançamento")}: ${preview.changed} ${pick(preview.changed, "mudaria", "mudariam")} para esta categoria${
                  preview.kept_manual > 0
                    ? ` e ${preview.kept_manual} ${pick(preview.kept_manual, "fica", "ficam")} como você escolheu à mão`
                    : ""
                }.`}
          </p>
          {preview.examples.length > 0 && (
            <ul className="divide-line divide-y">
              {preview.examples.map((example, index) => (
                <li
                  key={`${example.posted_on}-${index}`}
                  className="flex flex-wrap justify-between gap-x-3 py-1"
                >
                  <span className="min-w-0 break-words">
                    <span className="text-muted">{formatDate(example.posted_on)} · </span>
                    {example.description}
                    <span className="text-muted">
                      {" "}
                      ·{" "}
                      {example.category_id
                        ? (names.get(example.category_id) ?? "Categoria")
                        : "sem categoria"}
                    </span>
                  </span>
                  <span className="tabular-nums">
                    {formatMoney(example.amount, example.currency, hidden)}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </form>
  );
}
