"use client";

import { useCallback, useId, useState } from "react";

import { MoneyInput } from "@/components/number-input";
import { LoadError } from "@/components/load-error";
import { Modal } from "@/components/modal";
import { RevealGate } from "@/components/reveal-gate";
import { FIELD, LABEL, PRIMARY } from "@/components/trade-form";
import {
  BTN_DANGER,
  BTN_LINK,
  BTN_PRIMARY,
  BTN_SECONDARY,
  CARD,
  CARD_TITLE,
  ROW_ACTION,
  ROW_QUIET,
} from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import type { FinanceCategory } from "@/lib/finance";
import { formatMoney } from "@/lib/format";
import { DECIMAL_HINT, todayIso } from "@/lib/forms";
import { count } from "@/lib/plural";
import {
  canPost,
  customAmount,
  customFormShown,
  formFromRecurring,
  MAX_DESCRIPTION,
  MAX_RECURRING,
  parseRecurringForm,
  recurrenceText,
  shortDate,
  startingAmount,
  STATE_LABEL,
  suggestionLabel,
  unsignedAmount,
  type RecurringForm,
} from "@/lib/recurring";

type Message = { ok: boolean; text: string } | null;

/** Valor com sinal e ícone (não só cor): saída em tinta normal, entrada em verde. */
function SignedAmount({
  amount,
  currency,
  hidden,
}: {
  amount: string;
  currency: api.FinanceAccount["currency"];
  hidden: boolean;
}) {
  const out = amount.startsWith("-");
  return (
    <span className={`font-semibold tabular-nums ${out ? "text-ink" : "text-gain"}`}>
      {!hidden && <span aria-hidden="true">{out ? "− " : "+ "}</span>}
      {formatMoney(out ? amount.slice(1) : amount, currency, hidden)}
      <span className="sr-only">{out ? " (saída)" : " (entrada)"}</span>
    </span>
  );
}

function CategoryChoices({ categories }: { categories: FinanceCategory[] }) {
  return (
    <>
      <optgroup label="Gastos">
        {categories
          .filter((c) => c.kind === "expense")
          .map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
      </optgroup>
      <optgroup label="Receitas">
        {categories
          .filter((c) => c.kind === "income")
          .map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
      </optgroup>
    </>
  );
}

/**
 * Cartão "Recorrentes do mês" no topo dos Lançamentos: o que se repete (aluguel, internet,
 * assinaturas) e ainda não entrou neste mês. Nada é lançado sozinho: a pessoa confirma
 * cada mês com um toque, ou lança com outro valor (conta variável), ou pula.
 */
export function RecurringEntries({
  month,
  accounts,
  categories,
  hidden,
  onPosted,
  onModelsChanged,
}: {
  month: string;
  accounts: api.FinanceAccount[];
  categories: FinanceCategory[];
  hidden: boolean;
  /** Depois de criar, editar ou apagar um modelo em "Gerenciar" (sem remontar a aba, para a
   * janela seguir aberta): quem lê o histórico para sugerir recorrentes deve reler. */
  onModelsChanged?: () => void;
  /**
   * Depois de lançar: relê a lista e os saldos. A aba remonta (a chave da tela muda), e com
   * ela este cartão lê o mês de novo; o mesmo vale ao editar ou apagar um lançamento, que
   * pode fazer um recorrente "chegar" ou voltar a faltar.
   */
  onPosted: () => Promise<void>;
}) {
  const load = useCallback(() => api.getRecurringDue(month), [month]);
  const due = useResource(load);
  const [managing, setManaging] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [message, setMessage] = useState<Message>(null);
  const headingId = useId();
  const names = new Map(accounts.map((a) => [a.id, a]));
  const active = accounts.filter((a) => !a.archived);
  const today = todayIso();

  async function run(item: api.RecurringOccurrence, action: () => Promise<string>, posted = false) {
    setBusy(item.recurring_id);
    setMessage(null);
    try {
      const text = await action();
      // Lançar remonta a aba (e este cartão com ela): só aí o mês é lido de novo.
      await (posted ? onPosted() : due.reload());
      setMessage({ ok: true, text });
    } catch (err) {
      setMessage({ ok: false, text: err instanceof Error ? err.message : "Não deu certo." });
    } finally {
      setBusy(null);
    }
  }

  const post = (item: api.RecurringOccurrence, amount?: string) =>
    run(
      item,
      async () => {
        await api.postRecurring(item.recurring_id, month, amount);
        return `${item.description} lançado.`;
      },
      true,
    );
  const skip = (item: api.RecurringOccurrence) =>
    run(item, async () => {
      await api.skipRecurring(item.recurring_id, month);
      return `${item.description} pulado neste mês.`;
    });
  const reopen = (item: api.RecurringOccurrence) =>
    run(item, async () => {
      await api.reopenRecurring(item.recurring_id, month);
      return `${item.description} voltou para a lista.`;
    });

  const empty = due.state.kind === "ready" && due.state.data.length === 0;
  return (
    // Sem nenhum previsto, uma linha só: o que importa na tela é a lista de baixo.
    <section
      aria-labelledby={headingId}
      className={empty ? "flex flex-col gap-2" : `${CARD} gap-3`}
    >
      <div
        className={
          empty ? "sr-only" : "flex flex-wrap items-center justify-between gap-x-3 gap-y-1"
        }
      >
        <h2 id={headingId} className={CARD_TITLE}>
          Recorrentes do mês
        </h2>
        {!empty && (
          <button type="button" onClick={() => setManaging(true)} className={BTN_LINK}>
            Gerenciar
          </button>
        )}
      </div>

      {due.state.kind === "loading" && (
        <div role="status" className="bg-mist h-16 animate-pulse rounded-xl">
          <span className="sr-only">Carregando os recorrentes…</span>
        </div>
      )}
      {due.state.kind === "error" && <LoadError message={due.state.message} onRetry={due.reload} />}
      {due.state.kind === "ready" && (
        <OccurrenceList
          items={due.state.data}
          accounts={names}
          hidden={hidden}
          today={today}
          busy={busy}
          onPost={post}
          onSkip={skip}
          onReopen={reopen}
          onManage={() => setManaging(true)}
        />
      )}
      <p
        role="status"
        className={`text-sm empty:hidden ${message?.ok === false ? "text-loss" : "text-muted"}`}
      >
        {message?.text ?? ""}
      </p>

      <Modal open={managing} onClose={() => setManaging(false)} title="Lançamentos recorrentes">
        {managing && (
          <RevealGate hidden={hidden}>
            <Manager
              month={month}
              accounts={accounts}
              active={active}
              categories={categories}
              hidden={hidden}
              onChanged={async () => {
                onModelsChanged?.();
                await due.reload();
              }}
            />
          </RevealGate>
        )}
      </Modal>
    </section>
  );
}

export function OccurrenceList({
  items,
  accounts,
  hidden,
  today,
  busy,
  onPost,
  onSkip,
  onReopen,
  onManage,
}: {
  items: api.RecurringOccurrence[];
  accounts: Map<string, api.FinanceAccount>;
  hidden: boolean;
  today: string;
  busy: string | null;
  onPost: (item: api.RecurringOccurrence, amount?: string) => Promise<void>;
  onSkip: (item: api.RecurringOccurrence) => Promise<void>;
  onReopen: (item: api.RecurringOccurrence) => Promise<void>;
  onManage: () => void;
}) {
  if (items.length === 0) {
    return (
      <p className="text-muted text-sm">
        Nada recorrente previsto para este mês.{" "}
        <button type="button" onClick={onManage} className="text-brand font-medium hover:underline">
          Ver ou cadastrar recorrentes
        </button>
      </p>
    );
  }
  const open = items.filter((i) => i.state === "open" || i.state === "arrived").length;
  return (
    <>
      <p className="text-muted text-sm">
        {open === 0
          ? "Tudo resolvido neste mês."
          : `${count(open, "recorrente")} por resolver. Nada é lançado sozinho: confirme cada um.`}
      </p>
      <ul className="divide-line divide-y">
        {items.map((item) => (
          <OccurrenceRow
            key={item.recurring_id}
            item={item}
            account={accounts.get(item.account_id)}
            hidden={hidden}
            today={today}
            busy={busy === item.recurring_id}
            onPost={(amount) => onPost(item, amount)}
            onSkip={() => onSkip(item)}
            onReopen={() => onReopen(item)}
          />
        ))}
      </ul>
    </>
  );
}

export function OccurrenceRow({
  item,
  account,
  hidden,
  today,
  busy,
  onPost,
  onSkip,
  onReopen,
}: {
  item: api.RecurringOccurrence;
  account: api.FinanceAccount | undefined;
  hidden: boolean;
  today: string;
  busy: boolean;
  onPost: (amount?: string) => Promise<void>;
  onSkip: () => Promise<void>;
  onReopen: () => Promise<void>;
}) {
  const [custom, setCustom] = useState<string | null>(null);
  // Os valores estavam ocultos quando o campo abriu (então ele abriu vazio).
  const [openedHidden, setOpenedHidden] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const reached = canPost(item.date, today);
  const label = item.missing
    ? "Não apareceu no extrato"
    : item.state === "open" && !reached
      ? "Previsto"
      : STATE_LABEL[item.state];
  const quietOnly = item.state === "skipped" || (item.state !== "posted" && !reached);

  async function submitCustom(event: React.FormEvent) {
    event.preventDefault();
    const value = customAmount(item.amount, custom ?? "");
    if (value === null) {
      setError(`Informe o valor (${DECIMAL_HINT}).`);
      return;
    }
    setError(null);
    await onPost(value);
    setCustom(null);
  }

  return (
    <li className="flex flex-col gap-2 py-3">
      <div className="flex flex-wrap items-start justify-between gap-x-3 gap-y-1">
        <div className="min-w-0">
          <p className="font-medium break-words">{item.description}</p>
          <p className="text-muted text-xs">
            {account?.name ?? "Conta"} · {shortDate(item.date)} ·{" "}
            <span className={item.state === "posted" ? "text-gain font-medium" : ""}>
              {item.state === "posted" && <span aria-hidden="true">✓ </span>}
              {label}
            </span>
          </p>
        </div>
        <SignedAmount amount={item.amount} currency={account?.currency ?? "BRL"} hidden={hidden} />
      </div>

      {!customFormShown(custom !== null, hidden, openedHidden) ? (
        // Sem o botão de preencher à frente, a ação só de texto alinha com o texto da linha.
        <div className={`flex flex-wrap items-center gap-2 ${quietOnly ? "-ml-3" : ""}`}>
          {(item.state === "open" || item.state === "arrived") && (
            <>
              {reached && (
                <>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void onPost()}
                    aria-label={`${item.state === "arrived" ? "Lançar mesmo assim" : "Lançar"}: ${item.description}`}
                    className={BTN_PRIMARY}
                  >
                    {item.state === "arrived" ? "Lançar mesmo assim" : "Lançar"}
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => {
                      setCustom(startingAmount(item, hidden));
                      setOpenedHidden(hidden);
                    }}
                    aria-label={`Outro valor: ${item.description}`}
                    className={BTN_SECONDARY}
                  >
                    Outro valor
                  </button>
                </>
              )}
              <button
                type="button"
                disabled={busy}
                onClick={() => void onSkip()}
                aria-label={`Pular neste mês: ${item.description}`}
                className={ROW_QUIET}
              >
                Pular
              </button>
            </>
          )}
          {item.state === "skipped" && (
            <button
              type="button"
              disabled={busy}
              onClick={() => void onReopen()}
              aria-label={`Desfazer o pulo: ${item.description}`}
              className={ROW_QUIET}
            >
              Desfazer
            </button>
          )}
        </div>
      ) : (
        <CustomAmountForm
          item={item}
          currency={account?.currency ?? "BRL"}
          hidden={hidden}
          busy={busy}
          value={custom ?? ""}
          onChange={setCustom}
          onSubmit={(e) => void submitCustom(e)}
          onCancel={() => {
            setCustom(null);
            setError(null);
          }}
        />
      )}
      <p role="status" className="text-loss text-xs empty:hidden">
        {error ?? ""}
      </p>
    </li>
  );
}

/**
 * O campo de "outro valor" (conta de luz). Abre com a média dos últimos lançamentos do modelo,
 * se houver, para a pessoa só conferir; o texto vem selecionado, então digitar troca o valor.
 */
export function CustomAmountForm({
  item,
  currency,
  hidden,
  busy,
  value,
  onChange,
  onSubmit,
  onCancel,
}: {
  item: api.RecurringOccurrence;
  currency: api.FinanceAccount["currency"];
  hidden: boolean;
  busy: boolean;
  value: string;
  onChange: (value: string) => void;
  onSubmit: (event: React.FormEvent) => void;
  onCancel: () => void;
}) {
  const hintId = useId();
  return (
    <form onSubmit={onSubmit} className="flex flex-wrap items-end gap-2" noValidate>
      <label className="flex flex-col gap-1 text-xs font-medium">
        Valor deste mês
        <MoneyInput
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onFocus={(e) => e.currentTarget.select()}
          aria-describedby={item.suggested_amount !== null ? hintId : undefined}
          placeholder="342,50"
          autoFocus
          className="border-line bg-bg focus-visible:outline-brand w-32 rounded-xl border px-3 py-2 text-base focus-visible:outline-2 sm:text-sm"
        />
      </label>
      <button type="submit" disabled={busy} className={BTN_PRIMARY}>
        Lançar
      </button>
      <button type="button" onClick={onCancel} className={ROW_QUIET}>
        Cancelar
      </button>
      {item.suggested_amount !== null && (
        <p id={hintId} className="text-muted basis-full text-xs">
          {suggestionLabel(item.suggested_count)}:{" "}
          {formatMoney(unsignedAmount(item.suggested_amount), currency, hidden)}
        </p>
      )}
    </form>
  );
}

function Manager({
  month,
  accounts,
  active,
  categories,
  hidden,
  onChanged,
}: {
  month: string;
  accounts: api.FinanceAccount[];
  active: api.FinanceAccount[];
  categories: FinanceCategory[];
  hidden: boolean;
  onChanged: () => Promise<void>;
}) {
  const models = useResource(api.listRecurring);
  const [view, setView] = useState<"list" | "new" | api.Recurring>("list");
  const [confirming, setConfirming] = useState<string | null>(null);
  const [message, setMessage] = useState<Message>(null);
  const [busy, setBusy] = useState(false);
  const names = new Map(accounts.map((a) => [a.id, a]));

  async function saved() {
    setView("list");
    await Promise.all([models.reload(), onChanged()]);
  }

  async function remove(model: api.Recurring) {
    setBusy(true);
    setMessage(null);
    try {
      await api.deleteRecurring(model.id);
      setConfirming(null);
      setMessage({
        ok: true,
        text: `${model.description} apagado. Os lançamentos já criados ficam.`,
      });
      await Promise.all([models.reload(), onChanged()]);
    } catch (err) {
      setMessage({ ok: false, text: err instanceof Error ? err.message : "Não deu certo." });
    } finally {
      setBusy(false);
    }
  }

  if (view !== "list") {
    return (
      <RecurringFormView
        key={view === "new" ? "novo" : view.id}
        saved={view === "new" ? null : view}
        month={month}
        accounts={active}
        allAccounts={accounts}
        categories={categories}
        onSaved={saved}
        onCancel={() => setView("list")}
      />
    );
  }
  if (models.state.kind === "loading") {
    return (
      <div role="status" className="bg-mist h-24 animate-pulse rounded-xl">
        <span className="sr-only">Carregando os modelos…</span>
      </div>
    );
  }
  if (models.state.kind === "error") {
    return <LoadError message={models.state.message} onRetry={models.reload} />;
  }
  const list = models.state.data;
  return (
    <div className="flex flex-col gap-4">
      <p className="text-muted text-sm">
        Cadastre o que se repete (aluguel, internet, assinaturas). Nada é lançado sozinho: a cada
        mês você confirma no cartão &ldquo;Recorrentes do mês&rdquo;.
      </p>
      {list.length === 0 ? (
        <p className="text-muted text-sm">Nada cadastrado ainda.</p>
      ) : (
        <ul className="divide-line divide-y">
          {list.map((model) => {
            const account = names.get(model.account_id);
            return (
              <li key={model.id} className="flex flex-col gap-2 py-3">
                <div className="flex flex-wrap items-start justify-between gap-x-3 gap-y-1">
                  <div className="min-w-0">
                    <p className="font-medium break-words">{model.description}</p>
                    <p className="text-muted text-xs">
                      {account?.name ?? "Conta"}
                      {account?.archived ? " (arquivada)" : ""} · {recurrenceText(model)}
                    </p>
                  </div>
                  <SignedAmount
                    amount={model.amount}
                    currency={account?.currency ?? "BRL"}
                    hidden={hidden}
                  />
                </div>
                {confirming === model.id ? (
                  <div className="flex flex-wrap items-center gap-2 text-sm">
                    <span>Apagar este modelo? Os lançamentos já criados ficam.</span>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void remove(model)}
                      className={`${BTN_DANGER} min-h-11 px-4 text-xs sm:min-h-8`}
                    >
                      Apagar
                    </button>
                    <button type="button" onClick={() => setConfirming(null)} className={ROW_QUIET}>
                      Cancelar
                    </button>
                  </div>
                ) : (
                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      onClick={() => setView(model)}
                      aria-label={`Editar ${model.description}`}
                      className={ROW_ACTION}
                    >
                      Editar
                    </button>
                    <button
                      type="button"
                      onClick={() => setConfirming(model.id)}
                      aria-label={`Apagar ${model.description}`}
                      className={ROW_QUIET}
                    >
                      Apagar
                    </button>
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      )}
      <p
        role="status"
        className={`text-sm empty:hidden ${message?.ok === false ? "text-loss" : "text-muted"}`}
      >
        {message?.text ?? ""}
      </p>
      <div className="flex flex-wrap items-center gap-3">
        <button
          type="button"
          onClick={() => setView("new")}
          disabled={active.length === 0 || list.length >= MAX_RECURRING}
          className={PRIMARY}
        >
          Novo recorrente
        </button>
        {active.length === 0 && (
          <span className="text-muted text-sm">Cadastre uma conta antes.</span>
        )}
        {list.length >= MAX_RECURRING && (
          <span className="text-muted text-sm">
            Limite de {count(MAX_RECURRING, "recorrente")} atingido.
          </span>
        )}
      </div>
    </div>
  );
}

export function RecurringFormView({
  saved,
  month,
  accounts,
  allAccounts,
  categories,
  onSaved,
  onCancel,
}: {
  saved: api.Recurring | null;
  month: string;
  /** Contas ativas (as que aceitam lançamento novo). */
  accounts: api.FinanceAccount[];
  allAccounts: api.FinanceAccount[];
  categories: FinanceCategory[];
  onSaved: () => Promise<void>;
  onCancel: () => void;
}) {
  const [values, setValues] = useState<RecurringForm>(() => {
    const form = formFromRecurring(saved, month);
    return saved === null ? { ...form, accountId: accounts[0]?.id ?? "" } : form;
  });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const name = useId();
  const set = (key: keyof RecurringForm) => (e: { target: { value: string } }) =>
    setValues((current) => ({ ...current, [key]: e.target.value }));
  // Um modelo de conta arquivada continua editável: a conta dele aparece na lista.
  const choices =
    saved !== null && !accounts.some((a) => a.id === saved.account_id)
      ? [...allAccounts.filter((a) => a.id === saved.account_id), ...accounts]
      : accounts;

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    const parsed = parseRecurringForm(values);
    if (!parsed.ok) {
      setError(parsed.message);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      if (saved) await api.updateRecurring(saved.id, parsed.input);
      else await api.createRecurring(parsed.input);
      await onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu certo.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={(e) => void submit(e)} className="flex flex-col gap-4" noValidate>
      <fieldset className="flex flex-col gap-1.5">
        <legend className="mb-1.5 text-sm font-medium">Tipo</legend>
        <div className="bg-mist grid grid-cols-2 rounded-full p-1 text-sm font-semibold">
          {(["expense", "income"] as const).map((kind) => (
            <label
              key={kind}
              className={`has-focus-visible:outline-brand cursor-pointer rounded-full px-4 py-2 text-center has-focus-visible:outline-2 ${
                values.kind === kind ? "bg-surface text-ink shadow-sm" : "text-muted"
              }`}
            >
              <input
                type="radio"
                name={name}
                value={kind}
                checked={values.kind === kind}
                onChange={set("kind")}
                className="sr-only"
              />
              {kind === "expense" ? "Saída (gasto)" : "Entrada (receita)"}
            </label>
          ))}
        </div>
      </fieldset>
      <div className="grid gap-4 sm:grid-cols-2">
        <label className={`${LABEL} sm:col-span-2`}>
          Descrição
          <input
            value={values.description}
            maxLength={MAX_DESCRIPTION}
            onChange={set("description")}
            placeholder="Aluguel"
            className={FIELD}
          />
        </label>
        <label className={LABEL}>
          Valor
          <MoneyInput
            value={values.amount}
            onChange={set("amount")}
            placeholder="1.500,00"
            className={FIELD}
          />
        </label>
        <label className={LABEL}>
          Conta
          <select value={values.accountId} onChange={set("accountId")} className={FIELD}>
            {choices.map((a) => (
              <option key={a.id} value={a.id}>
                {a.name}
                {a.archived ? " (arquivada)" : ""}
              </option>
            ))}
          </select>
        </label>
        <label className={`${LABEL} sm:col-span-2`}>
          Categoria
          <select value={values.categoryId} onChange={set("categoryId")} className={FIELD}>
            <option value="">Pelas regras (ou sem categoria)</option>
            <CategoryChoices categories={categories} />
          </select>
        </label>
        <label className={LABEL}>
          Dia do mês
          <input
            type="number"
            inputMode="numeric"
            min={1}
            max={31}
            value={values.day}
            onChange={set("day")}
            className={FIELD}
          />
          <span className="text-muted text-xs font-normal">
            Em mês mais curto vale o último dia.
          </span>
        </label>
        <label className={LABEL}>
          Repete a cada (meses)
          <input
            type="number"
            inputMode="numeric"
            min={1}
            max={60}
            value={values.every}
            onChange={set("every")}
            className={FIELD}
          />
          <span className="text-muted text-xs font-normal">1 = todo mês; 12 = todo ano.</span>
        </label>
        <label className={LABEL}>
          Começa em
          <input type="month" value={values.start} onChange={set("start")} className={FIELD} />
        </label>
        <label className={LABEL}>
          Termina em (opcional)
          <input type="month" value={values.end} onChange={set("end")} className={FIELD} />
        </label>
      </div>
      <p role="status" className="text-loss text-sm empty:hidden">
        {error ?? ""}
      </p>
      <div className="flex flex-wrap items-center gap-3">
        <button type="submit" disabled={busy} className={PRIMARY}>
          {busy ? "Salvando…" : saved ? "Salvar alterações" : "Cadastrar recorrente"}
        </button>
        <button type="button" onClick={onCancel} className={BTN_SECONDARY}>
          Voltar à lista
        </button>
      </div>
    </form>
  );
}
