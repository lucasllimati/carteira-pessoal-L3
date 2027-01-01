"use client";

import { useState } from "react";

import { MoneyInput } from "@/components/number-input";
import { Modal } from "@/components/modal";
import { RevealGate } from "@/components/reveal-gate";
import { FIELD, LABEL, PRIMARY } from "@/components/trade-form";
import type { KindFilter } from "@/lib/account-kinds";
import * as api from "@/lib/api";
import { ACCOUNT_KINDS, INSTITUTIONS, institutionLabel, type FinanceCategory } from "@/lib/finance";
import { formatDate, formatMoney } from "@/lib/format";
import { count } from "@/lib/plural";
import { DECIMAL_HINT, parseDecimalInput, todayIso } from "@/lib/forms";
import { BTN_LINK, ROW_LINK, ROW_QUIET } from "@/components/ui";
import { useResource } from "@/components/use-resource";

import { KindChips } from "./kind-filter";
import { StarterSection } from "./starter-section";
import { CategoryDetails } from "./subcategory-list";

export function AccountsTab({
  accounts,
  categories,
  hidden,
  onChanged,
}: {
  accounts: api.FinanceAccount[];
  categories: FinanceCategory[];
  hidden: boolean;
  onChanged: () => Promise<void>;
}) {
  const [editing, setEditing] = useState<api.FinanceAccount | "new" | null>(null);
  const [kind, setKind] = useState<KindFilter>("all");
  const chosen = accounts.some((account) => account.kind === kind) ? kind : "all";

  return (
    <div className="flex flex-col gap-8">
      <section aria-labelledby="fin-accounts-list" className="flex flex-col gap-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 id="fin-accounts-list" className="font-display text-lg font-semibold">
            Contas
          </h2>
          <button type="button" onClick={() => setEditing("new")} className={PRIMARY}>
            Nova conta
          </button>
        </div>
        {accounts.length === 0 ? (
          <p className="bg-surface text-muted rounded-2xl p-5 text-sm sm:p-6">
            Nenhuma conta ainda. Cadastre a conta do banco com o saldo de um dia; depois importe o
            extrato OFX ou lance à mão.
          </p>
        ) : (
          <>
            <KindChips accounts={accounts} value={chosen} onChange={setKind} />
            <ul className="grid items-start gap-3 sm:grid-cols-2 xl:grid-cols-3">
              {accounts
                .filter((account) => chosen === "all" || account.kind === chosen)
                .map((account) => (
                  <AccountCard
                    key={account.id}
                    account={account}
                    hidden={hidden}
                    onEdit={() => setEditing(account)}
                    onChanged={onChanged}
                  />
                ))}
            </ul>
          </>
        )}
      </section>

      <Categories categories={categories} onChanged={onChanged} />

      <Modal
        open={editing !== null}
        onClose={() => setEditing(null)}
        title={editing === "new" ? "Nova conta" : "Editar conta"}
      >
        {editing !== null && (
          <RevealGate hidden={hidden && editing !== "new"}>
            <AccountForm
              key={editing === "new" ? "nova" : editing.id}
              saved={editing === "new" ? null : editing}
              accounts={accounts}
              onSaved={async () => {
                setEditing(null);
                await onChanged();
              }}
            />
          </RevealGate>
        )}
      </Modal>
    </div>
  );
}

const TAG = "bg-mist text-ink rounded-full px-2 py-0.5 text-xs font-medium";
/** De onde vem o que está na conta: a pessoa vê antes de editar ou apagar. */
const SOURCES: Record<api.FinanceAccount["source"], { label: string; hint: string }> = {
  bank: { label: "Open Finance", hint: "O banco manda os lançamentos sozinho." },
  bank_off: {
    label: "Open Finance desligado",
    hint: "Os lançamentos vieram do banco, mas a ligação foi desfeita.",
  },
  file: { label: "Arquivo", hint: "Tem lançamentos de um extrato importado." },
  manual: { label: "Manual", hint: "Tudo aqui foi digitado por você." },
};

/** Uma conta em cartão: banco e final, nome, o saldo em destaque e o que dá para fazer com ela. */
export function AccountCard({
  account,
  hidden,
  onEdit,
  onChanged,
}: {
  account: api.FinanceAccount;
  hidden: boolean;
  onEdit: () => void;
  onChanged: () => Promise<void>;
}) {
  const [deleting, setDeleting] = useState(false);
  const [word, setWord] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const source = SOURCES[account.source];
  const linked = account.source === "bank";
  const kind = ACCOUNT_KINDS.find((option) => option.value === account.kind)?.label;

  async function remove() {
    setBusy(true);
    setError(null);
    try {
      await api.deleteFinanceAccount(account.id, account.transactions > 0 ? word : undefined);
      await onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu certo.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <li className="bg-surface flex flex-col gap-3 rounded-2xl p-4">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="text-muted text-sm">
            {institutionLabel(account.institution)}
            {account.last4 ? ` · final ${account.last4}` : ""}
          </p>
          <p className="font-semibold break-words">
            {account.name}
            {account.archived && (
              <span className="bg-mist text-ink ml-2 rounded-full px-2 py-0.5 text-xs font-medium">
                arquivada
              </span>
            )}
          </p>
        </div>
        <div className="flex shrink-0 flex-col items-end gap-1">
          {kind && <span className={TAG}>{kind}</span>}
          <span className={TAG} title={source.hint}>
            {source.label}
          </span>
        </div>
      </div>
      <p className="text-2xl font-semibold tabular-nums">
        {formatMoney(account.balance, account.currency, hidden)}
      </p>
      <p className="text-muted text-xs">
        {count(account.transactions, "lançamento")} · saldo inicial{" "}
        {formatMoney(account.opening_balance, account.currency, hidden)} em{" "}
        {formatDate(account.opening_date)}
      </p>
      {linked && (
        <p className="text-muted text-xs">
          Ligada ao banco: para apagar, desligue antes na aba Bancos. Para só escondê-la, edite e
          arquive.
        </p>
      )}
      <div className="flex items-center gap-4">
        <button
          type="button"
          onClick={onEdit}
          className={ROW_LINK}
          aria-label={`Editar ${account.name}`}
        >
          Editar
        </button>
        {!linked && (
          <button
            type="button"
            onClick={() => setDeleting(!deleting)}
            className={ROW_QUIET}
            aria-label={`Apagar ${account.name}`}
            aria-expanded={deleting}
          >
            Apagar
          </button>
        )}
      </div>
      {deleting && (
        <div className="bg-mist flex flex-wrap items-end gap-2 rounded-lg p-3 text-sm">
          {account.transactions > 0 ? (
            <label className="flex flex-col gap-1">
              <span>
                Apaga a conta e os {account.transactions} lançamentos dela. Para só escondê-la,
                edite e arquive. Digite APAGAR para confirmar.
              </span>
              <input
                value={word}
                onChange={(e) => setWord(e.target.value)}
                className="border-line bg-bg w-32 rounded-xl border px-2 py-1"
                autoComplete="off"
              />
            </label>
          ) : (
            <span>Apagar a conta {account.name}?</span>
          )}
          <button
            type="button"
            disabled={busy || (account.transactions > 0 && word !== "APAGAR")}
            onClick={() => void remove()}
            className="text-loss font-semibold hover:underline disabled:opacity-60"
          >
            Apagar conta
          </button>
          <button
            type="button"
            onClick={() => setDeleting(false)}
            className="text-muted hover:underline"
          >
            Cancelar
          </button>
        </div>
      )}
      <p role="status" className="text-loss text-sm empty:hidden">
        {error ?? ""}
      </p>
    </li>
  );
}

function AccountForm({
  saved,
  accounts,
  onSaved,
}: {
  saved: api.FinanceAccount | null;
  accounts: api.FinanceAccount[];
  onSaved: () => Promise<void>;
}) {
  const [values, setValues] = useState(() => ({
    name: saved?.name ?? "",
    institution: saved?.institution ?? "inter",
    kind: saved?.kind ?? "checking",
    currency: saved?.currency ?? "BRL",
    opening_balance: saved ? saved.opening_balance.replace(".", ",") : "0,00",
    opening_date: saved?.opening_date ?? todayIso(),
    number: "",
    clear_number: false,
    archived: saved?.archived ?? false,
    closing_day: saved?.closing_day ? String(saved.closing_day) : "",
    due_day: saved?.due_day ? String(saved.due_day) : "",
    credit_limit: saved?.credit_limit ? saved.credit_limit.replace(".", ",") : "",
    payment_account_id: saved?.payment_account_id ?? "",
  }));
  const card = values.kind === "credit_card";
  // Conta nova: pergunta só quanto tem hoje. Quem vai trazer meses passados abre a data.
  const [past, setPast] = useState(Boolean(saved));
  const simple = !card && !past;
  const balanceLabel = card
    ? "Dívida antiga"
    : simple
      ? "Quanto tem na conta agora"
      : "Saldo no começo do dia";
  const payers = accounts.filter(
    (a) => a.kind !== "credit_card" && a.id !== saved?.id && a.currency === values.currency,
  );
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (key: keyof typeof values) => (e: { target: { value: string } }) =>
    setValues((current) => ({ ...current, [key]: e.target.value }));

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    const raw = values.opening_balance.trim();
    const negative = raw.startsWith("-");
    const opening = parseDecimalInput(negative ? raw.slice(1) : raw, 2);
    if (opening === null) {
      setError(`${balanceLabel}: ${DECIMAL_HINT}.`);
      return;
    }
    if (!values.name.trim()) {
      setError("Dê um nome para a conta.");
      return;
    }
    const closing = Number(values.closing_day);
    const due = Number(values.due_day);
    if (card && !(closing >= 1 && closing <= 31 && due >= 1 && due <= 31)) {
      setError("Cartão: informe os dias de fechamento e vencimento (1 a 31).");
      return;
    }
    const limit = values.credit_limit.trim() ? parseDecimalInput(values.credit_limit, 2) : null;
    if (values.credit_limit.trim() && limit === null) {
      setError(`Limite: ${DECIMAL_HINT}.`);
      return;
    }
    const input: api.FinanceAccountInput = {
      name: values.name.trim(),
      institution: values.institution,
      kind: values.kind,
      currency: values.currency as api.FinanceAccountInput["currency"],
      opening_balance: negative ? `-${opening}` : opening,
      opening_date: values.opening_date,
      number: values.number.trim() || null,
      clear_number: values.clear_number,
      archived: values.archived,
      closing_day: card ? closing : null,
      due_day: card ? due : null,
      credit_limit: card ? limit : null,
      payment_account_id: card && values.payment_account_id ? values.payment_account_id : null,
    };
    setBusy(true);
    setError(null);
    try {
      if (saved) await api.updateFinanceAccount(saved.id, input);
      else await api.createFinanceAccount(input);
      await onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu certo.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={(e) => void submit(e)} className="flex flex-col gap-4" noValidate>
      <div className="grid gap-4 sm:grid-cols-2">
        <label className={`${LABEL} sm:col-span-2`}>
          Nome
          <input
            value={values.name}
            maxLength={60}
            onChange={set("name")}
            placeholder="Conta do Inter"
            className={FIELD}
          />
        </label>
        <label className={LABEL}>
          Instituição
          <select value={values.institution} onChange={set("institution")} className={FIELD}>
            {INSTITUTIONS.map((item) => (
              <option key={item.value} value={item.value}>
                {item.label}
              </option>
            ))}
          </select>
        </label>
        <label className={LABEL}>
          Tipo
          <select value={values.kind} onChange={set("kind")} className={FIELD}>
            {ACCOUNT_KINDS.map((item) => (
              <option key={item.value} value={item.value}>
                {item.label}
              </option>
            ))}
          </select>
        </label>
        <label className={LABEL}>
          {card ? "Dívida antiga (com sinal de menos)" : simple ? `${balanceLabel}?` : balanceLabel}
          <MoneyInput
            allowNegative
            aria-describedby="fin-saldo-dica"
            value={values.opening_balance}
            onChange={set("opening_balance")}
            className={FIELD}
          />
        </label>
        {!simple && (
          <label className={LABEL}>
            {card ? "Data dessa dívida" : "De que dia é esse saldo"}
            <input
              type="date"
              value={values.opening_date}
              onChange={set("opening_date")}
              className={FIELD}
            />
          </label>
        )}
        <p id="fin-saldo-dica" className="text-muted text-xs sm:col-span-2">
          {card
            ? "A dívida antiga é só o que você já devia e não vai aparecer em nenhuma fatura importada. Exemplo: -350,00. Se vai importar todas as faturas, deixe 0,00."
            : simple
              ? "O app soma o que entrar e sair de hoje em diante. Não sabe o valor? Deixe 0,00 e corrija depois."
              : "O app parte desse saldo e soma os lançamentos desse dia em diante. Exemplo: se o extrato começa em 1º de março, informe quanto havia na conta antes do primeiro lançamento desse dia."}
        </p>
        {!card && !saved && (
          <button
            type="button"
            onClick={() => {
              if (past) setValues((current) => ({ ...current, opening_date: todayIso() }));
              setPast(!past);
            }}
            className={`${BTN_LINK} self-start justify-self-start text-left sm:col-span-2`}
          >
            {past
              ? "Só quero informar o saldo de hoje"
              : "Vou importar o extrato de meses passados"}
          </button>
        )}
        <label className={LABEL}>
          Moeda
          <select value={values.currency} onChange={set("currency")} className={FIELD}>
            <option value="BRL">Real (R$)</option>
            <option value="USD">Dólar (US$)</option>
          </select>
        </label>
        {card && (
          <>
            <label className={LABEL}>
              Dia do fechamento
              <input
                inputMode="numeric"
                value={values.closing_day}
                maxLength={2}
                onChange={set("closing_day")}
                placeholder="10"
                className={FIELD}
              />
            </label>
            <label className={LABEL}>
              Dia do vencimento
              <input
                inputMode="numeric"
                value={values.due_day}
                maxLength={2}
                onChange={set("due_day")}
                placeholder="17"
                className={FIELD}
              />
            </label>
            <label className={LABEL}>
              Limite (opcional)
              <MoneyInput
                value={values.credit_limit}
                onChange={set("credit_limit")}
                placeholder="5.000,00"
                className={FIELD}
              />
            </label>
            <label className={LABEL}>
              Conta que paga a fatura
              <select
                value={values.payment_account_id}
                onChange={set("payment_account_id")}
                className={FIELD}
              >
                <option value="">Escolher na hora</option>
                {payers.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.name}
                  </option>
                ))}
              </select>
            </label>
          </>
        )}
        <label className={LABEL}>
          {card ? "Número do cartão (opcional)" : "Número da conta (opcional)"}
          <input
            inputMode="numeric"
            value={values.number}
            maxLength={30}
            onChange={set("number")}
            autoComplete="off"
            placeholder={saved?.last4 ? `final ${saved.last4}` : "só para reconhecer o OFX"}
            className={FIELD}
          />
        </label>
      </div>
      <p className="text-muted text-xs">
        O número não fica guardado: só um código para reconhecer o extrato e os 4 últimos dígitos,
        cifrados. O primeiro OFX importado faz isso sozinho.
      </p>
      {saved?.last4 && (
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={values.clear_number}
            onChange={(e) =>
              setValues((current) => ({ ...current, clear_number: e.target.checked }))
            }
          />
          Esquecer o número (final {saved.last4}): o próximo OFX grava o dele
        </label>
      )}
      {saved && (
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={values.archived}
            onChange={(e) => setValues((current) => ({ ...current, archived: e.target.checked }))}
          />
          Arquivada (some das telas, o histórico fica)
        </label>
      )}
      <p role="status" className="text-loss text-sm empty:hidden">
        {error ?? ""}
      </p>
      <button type="submit" disabled={busy} className={`${PRIMARY} self-start`}>
        {busy ? "Salvando…" : saved ? "Salvar alterações" : "Cadastrar conta"}
      </button>
    </form>
  );
}

function Categories({
  categories,
  onChanged,
}: {
  categories: FinanceCategory[];
  onChanged: () => Promise<void>;
}) {
  const [adding, setAdding] = useState<{ kind: "expense" | "income"; name: string }>({
    kind: "expense",
    name: "",
  });
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const subcategories = useResource(api.listSubcategories);
  const [open, setOpen] = useState<string | null>(null);

  async function run(action: () => Promise<unknown>, text: string) {
    setMessage(null);
    try {
      await action();
      setMessage({ ok: true, text });
      await Promise.all([subcategories.reload(), onChanged()]);
    } catch (err) {
      setMessage({ ok: false, text: err instanceof Error ? err.message : "Não deu certo." });
    }
  }

  return (
    <section aria-labelledby="fin-categories" className="flex flex-col gap-3">
      <div>
        <h2 id="fin-categories" className="font-display text-lg font-semibold">
          Categorias
        </h2>
        <p className="text-muted text-sm">
          Toque no nome para dizer para que ela serve e criar subcategorias.
        </p>
        <p className="text-muted text-sm">
          Apagar uma categoria leva os lançamentos e as regras dela para Outros (ou Outras
          receitas).
        </p>
        <p className="text-muted text-sm">
          <strong className="text-ink">Dinheiro que foi para investimentos:</strong> use &quot;Não
          contar&quot; na categoria. Ela sai dos gastos e das receitas, e o saldo da conta continua
          certo.
        </p>
        <p className="text-muted text-sm">
          <strong className="text-ink">Pagou algo para outra pessoa:</strong> deixe a compra na
          categoria dela, abra o gasto e use &quot;Dividir com pessoas&quot;. Só a sua parte conta,
          e o resto vai para A receber.
        </p>
      </div>
      <StarterSection
        onDone={async () => {
          await Promise.all([subcategories.reload(), onChanged()]);
        }}
      />
      <form
        className="flex flex-wrap items-end gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          const name = adding.name.trim();
          if (!name) return;
          void run(async () => {
            await api.createFinanceCategory(adding.kind, name);
            setAdding({ ...adding, name: "" });
          }, `Categoria ${name} criada.`);
        }}
      >
        <label className="flex flex-col gap-1 text-xs">
          <span className="text-muted">Tipo</span>
          <select
            value={adding.kind}
            onChange={(e) => setAdding({ ...adding, kind: e.target.value as "expense" | "income" })}
            className="border-line bg-bg h-11 rounded-xl border px-2 py-1.5 text-sm sm:h-9"
          >
            <option value="expense">Gasto</option>
            <option value="income">Receita</option>
          </select>
        </label>
        <label className="flex flex-col gap-1 text-xs">
          <span className="text-muted">Nova categoria</span>
          <input
            value={adding.name}
            maxLength={40}
            onChange={(e) => setAdding({ ...adding, name: e.target.value })}
            className="border-line bg-bg h-11 rounded-xl border px-2 py-1.5 text-sm sm:h-9"
          />
        </label>
        <button type="submit" className={ROW_LINK}>
          Adicionar
        </button>
      </form>
      <p
        role="status"
        className={`text-sm empty:hidden ${message?.ok === false ? "text-loss" : "text-muted"}`}
      >
        {message?.text ?? ""}
      </p>
      <div className="grid gap-4 sm:grid-cols-2">
        {(["expense", "income"] as const).map((kind) => (
          <ul
            key={kind}
            aria-label={kind === "expense" ? "Categorias de gasto" : "Categorias de receita"}
            className="bg-surface divide-line divide-y rounded-2xl text-sm"
          >
            {categories
              .filter((c) => c.kind === kind)
              .map((c) => (
                <li key={c.id} className="flex flex-col gap-2 px-3 py-2">
                  <CategoryRow
                    category={c}
                    subcategories={
                      subcategories.state.kind === "ready"
                        ? subcategories.state.data.filter((s) => s.category_id === c.id).length
                        : 0
                    }
                    open={open === c.id}
                    onOpen={() => setOpen(open === c.id ? null : c.id)}
                    run={run}
                  />
                  {open === c.id &&
                    (subcategories.state.kind === "ready" ? (
                      <CategoryDetails
                        category={c}
                        items={subcategories.state.data.filter((s) => s.category_id === c.id)}
                        run={run}
                      />
                    ) : subcategories.state.kind === "error" ? (
                      <button
                        type="button"
                        onClick={() => void subcategories.reload()}
                        className={ROW_LINK}
                      >
                        Não deu para ler. Tentar de novo
                      </button>
                    ) : (
                      <p role="status">Carregando…</p>
                    ))}
                </li>
              ))}
          </ul>
        ))}
      </div>
    </section>
  );
}

function CategoryRow({
  category,
  subcategories,
  open,
  onOpen,
  run,
}: {
  category: FinanceCategory;
  /** Quantas ela tem. */
  subcategories: number;
  open: boolean;
  onOpen: () => void;
  run: (action: () => Promise<unknown>, text: string) => Promise<void>;
}) {
  const [renaming, setRenaming] = useState<string | null>(null);
  if (renaming !== null) {
    return (
      <form
        className="flex items-center gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          void run(() => api.renameFinanceCategory(category.id, renaming), "Categoria renomeada.");
          setRenaming(null);
        }}
      >
        <label className="sr-only" htmlFor={`rename-${category.id}`}>
          Novo nome de {category.name}
        </label>
        <input
          id={`rename-${category.id}`}
          value={renaming}
          maxLength={40}
          autoFocus
          onChange={(e) => setRenaming(e.target.value)}
          className="border-line bg-bg flex-1 rounded-xl border px-2 py-1"
        />
        <button type="submit" className={ROW_LINK}>
          Salvar
        </button>
        <button type="button" onClick={() => setRenaming(null)} className={ROW_QUIET}>
          Cancelar
        </button>
      </form>
    );
  }
  return (
    <div className="flex flex-col justify-between gap-x-2 sm:flex-row sm:items-center">
      <button
        type="button"
        aria-expanded={open}
        onClick={onOpen}
        className="focus-visible:outline-brand flex min-h-11 min-w-0 flex-col justify-center text-left hover:underline focus-visible:outline-2 sm:min-h-8"
      >
        <span className="flex gap-1.5 break-words">
          <span aria-hidden="true">{open ? "▾" : "▸"}</span>
          <span className="min-w-0">{category.name}</span>
        </span>
        {(category.neutral || subcategories > 0) && (
          <span className="text-muted text-xs">
            {[
              category.neutral && "fora dos totais",
              subcategories > 0 && count(subcategories, "subcategoria", "subcategorias"),
            ]
              .filter(Boolean)
              .join(" · ")}
          </span>
        )}
      </button>
      {!category.fallback && (
        <span className="-ml-2 flex flex-wrap gap-1 sm:ml-0 sm:justify-end">
          <button
            type="button"
            aria-pressed={category.neutral}
            onClick={() =>
              void run(
                () => api.setFinanceCategoryNeutral(category.id, !category.neutral),
                category.neutral
                  ? `${category.name} voltou a contar nos totais.`
                  : `${category.name} saiu dos totais de gasto e receita.`,
              )
            }
            className={ROW_QUIET}
            aria-label={`Fora dos totais: ${category.name}`}
          >
            {category.neutral ? "Contar" : "Não contar"}
          </button>
          <button
            type="button"
            onClick={() => setRenaming(category.name)}
            className={ROW_LINK}
            aria-label={`Renomear ${category.name}`}
          >
            Renomear
          </button>
          <button
            type="button"
            onClick={() =>
              void run(
                () => api.deleteFinanceCategory(category.id),
                `${category.name} apagada: os lançamentos foram para a categoria de sobra.`,
              )
            }
            className={ROW_QUIET}
            aria-label={`Apagar ${category.name}`}
          >
            Apagar
          </button>
        </span>
      )}
    </div>
  );
}
