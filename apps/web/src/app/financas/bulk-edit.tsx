"use client";

import { useId, useState } from "react";

import { LoadError } from "@/components/load-error";
import { BTN_PRIMARY, BTN_SECONDARY, FIELD, LABEL } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import type { FinanceCategory } from "@/lib/finance";
import { addDays } from "@/lib/agenda";
import { todayIso } from "@/lib/forms";
import { AUTO_WAY, WAY_CHOICES } from "@/lib/payment-ways";
import { count } from "@/lib/plural";
import { debtors } from "@/lib/settlement";
import { parseTags, tagError } from "@/lib/tags";

import { CategoryOptions } from "./category-options";
import { SubcategoryField } from "./subcategory-field";
import { WayOptions } from "./way-entries";

type YesNo = "" | "yes" | "no";
const flag = (value: YesNo) => (value === "" ? undefined : value === "yes");

/** O tipo de categoria que serve para todos; `null` se há de mais de um tipo ou transferência. */
export function sharedKind(
  items: api.FinanceTransaction[],
  cards: ReadonlySet<string>,
): "expense" | "income" | null {
  if (items.some((item) => item.transfer_id !== null)) return null;
  // No cartão, o que entra é estorno: diminui o gasto.
  const kinds = new Set(
    items.map((item) =>
      item.amount.startsWith("-") || cards.has(item.account_id) ? "expense" : "income",
    ),
  );
  return kinds.size === 1 ? ([...kinds][0] as "expense" | "income") : null;
}

/** Mudar vários lançamentos de uma vez: só o que a pessoa escolher; o resto fica como está. */
export function BulkEdit({
  items,
  accounts,
  categories,
  onSaved,
}: {
  items: api.FinanceTransaction[];
  accounts: api.FinanceAccount[];
  categories: FinanceCategory[];
  /** `canUndo`: só mudou campos do lançamento, e não de quem ele é. */
  onSaved: (canUndo: boolean) => Promise<void>;
}) {
  const subcategories = useResource(api.listSubcategories);
  const [category, setCategory] = useState("");
  const [subcategory, setSubcategory] = useState("");
  const [tags, setTags] = useState("");
  const [fixed, setFixed] = useState<YesNo>("");
  const [checked, setChecked] = useState<YesNo>("");
  const [way, setWay] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const cards = new Set(accounts.filter((a) => a.kind === "credit_card").map((a) => a.id));
  const kind = sharedKind(items, cards);

  async function save() {
    const added = parseTags(tags);
    const problem = tagError(added);
    if (problem) return setError(problem);
    const changes: api.SeveralChanges = {
      category_id: category || undefined,
      subcategory_id: subcategory || undefined,
      add_tags: added.length > 0 ? added : undefined,
      is_fixed: flag(fixed),
      reconciled: flag(checked),
      paid_with: way === AUTO_WAY ? AUTO_WAY : WAY_CHOICES.find((c) => c.value === way)?.value,
    };
    if (Object.values(changes).every((value) => value === undefined))
      return setError("Escolha o que mudar.");
    setBusy(true);
    setError(null);
    try {
      await api.updateEntries(
        items.map((item) => item.id),
        changes,
      );
      await onSaved(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu certo.");
    } finally {
      setBusy(false);
    }
  }

  // No cartão, a forma é o próprio cartão; transferência não é pagamento.
  const payable = items.every((i) => i.transfer_id === null && !cards.has(i.account_id));
  const spending = kind === "expense" && items.every((item) => item.amount.startsWith("-"));

  return (
    <div className="flex flex-col gap-6">
      {spending && <AssignForm items={items} onSaved={() => onSaved(false)} />}
      <form
        noValidate
        className="flex flex-col gap-4"
        onSubmit={(event) => {
          event.preventDefault();
          void save();
        }}
      >
        <p className="text-muted text-sm">
          Só muda o que você preencher aqui. O resto de cada lançamento fica como está.
        </p>
        {kind === null ? (
          <p className="bg-mist rounded-xl px-3 py-2 text-sm">
            Para mudar a categoria, marque só saídas ou só entradas, sem transferências.
          </p>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2">
            <label className={LABEL}>
              Categoria
              <select
                value={category}
                onChange={(e) => {
                  setCategory(e.target.value);
                  setSubcategory("");
                }}
                className={FIELD}
              >
                <option value="">Não mudar</option>
                <CategoryOptions categories={categories} kind={kind} />
              </select>
            </label>
            {subcategories.state.kind === "error" ? (
              <LoadError message={subcategories.state.message} onRetry={subcategories.reload} />
            ) : (
              <SubcategoryField
                category={category}
                value={subcategory}
                options={subcategories.state.kind === "ready" ? subcategories.state.data : []}
                onChange={setSubcategory}
                onCreated={subcategories.reload}
              />
            )}
          </div>
        )}
        <label className={LABEL}>
          Pôr etiquetas, separadas por vírgula
          <input
            value={tags}
            onChange={(e) => setTags(e.target.value)}
            placeholder="viagem, saúde"
            className={FIELD}
          />
        </label>
        <div className="grid gap-4 sm:grid-cols-2">
          <Choice label="Gasto fixo" value={fixed} onChange={setFixed} />
          <Choice label="Conferido com o banco" value={checked} onChange={setChecked} />
          {payable && (
            <label className={LABEL}>
              Forma de pagamento
              <select value={way} onChange={(e) => setWay(e.target.value)} className={FIELD}>
                <option value="">Não mudar</option>
                <WayOptions />
              </select>
            </label>
          )}
        </div>
        <p role="alert" className="text-loss text-sm empty:hidden">
          {error ?? ""}
        </p>
        <button type="submit" disabled={busy} className={`${BTN_PRIMARY} self-start max-sm:w-full`}>
          {busy ? "Salvando…" : `Mudar ${count(items.length, "lançamento", "lançamentos")}`}
        </button>
      </form>
    </div>
  );
}

/** Lembra de cobrar uma semana depois; o dia se muda em A receber. */
const REMIND_DAYS = 7;

/** "São de outra pessoa": os gastos marcados saem do que é seu e entram em A receber. */
function AssignForm({
  items,
  onSaved,
}: {
  items: api.FinanceTransaction[];
  onSaved: () => Promise<void>;
}) {
  const list = useId();
  const known = useResource(api.getReceivables);
  const [who, setWho] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function save() {
    if (who.trim() === "") return setError("Diga de quem são.");
    setBusy(true);
    setError(null);
    try {
      await api.assignExpenses(
        who,
        items.map((item) => item.id),
        addDays(todayIso(), REMIND_DAYS),
      );
      await onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu certo.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form
      noValidate
      className="border-line flex flex-col gap-3 border-b pb-6"
      onSubmit={(event) => {
        event.preventDefault();
        void save();
      }}
    >
      <p className="text-muted text-sm">
        Pagou por alguém? Os marcados deixam de contar como gasto seu e entram em A receber.
      </p>
      <div className="flex flex-wrap items-end gap-3">
        <label className={`${LABEL} min-w-0 flex-1 basis-48`}>
          De quem são?
          <input
            value={who}
            maxLength={60}
            list={list}
            onChange={(e) => setWho(e.target.value)}
            placeholder="Nome da pessoa"
            className={FIELD}
          />
        </label>
        <datalist id={list}>
          {known.state.kind === "ready" &&
            debtors(known.state.data.open).map((name) => <option key={name} value={name} />)}
        </datalist>
        <button type="submit" disabled={busy} className={BTN_SECONDARY}>
          {busy ? "Salvando…" : "São desta pessoa"}
        </button>
      </div>
      <p role="alert" className="text-loss text-sm empty:hidden">
        {error ?? ""}
      </p>
    </form>
  );
}

function Choice({
  label,
  value,
  onChange,
}: {
  label: string;
  value: YesNo;
  onChange: (value: YesNo) => void;
}) {
  return (
    <label className={LABEL}>
      {label}
      <select value={value} onChange={(e) => onChange(e.target.value as YesNo)} className={FIELD}>
        <option value="">Não mudar</option>
        <option value="yes">Sim</option>
        <option value="no">Não</option>
      </select>
    </label>
  );
}
