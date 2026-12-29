"use client";

import { useId, useState } from "react";

import { BTN_SECONDARY, FIELD, LABEL, NOTICE, ROW_LINK } from "@/components/ui";
import * as api from "@/lib/api";
import { type Draft, OWN_MONEY, type Purpose } from "@/lib/entry-editor";
import type { FinanceCategory } from "@/lib/finance";

import { SubcategoryField } from "./subcategory-field";

type Option = { value: Purpose; title: string; text: string };

const OUT: Option[] = [
  { value: "mine", title: "Gasto meu", text: "Conta no mês, na categoria que você escolher." },
  {
    value: "people",
    title: "Paguei por alguém ou dividi",
    text: "Diga quem te deve. Só a sua parte conta.",
  },
  {
    value: "owed",
    title: "Paguei o que eu devia",
    text: "Alguém comprou para mim e eu devolvi o dinheiro.",
  },
  {
    value: "moved",
    title: "Foi para outra conta minha",
    text: "Guardei, investi ou transferi. Não é gasto.",
  },
  { value: "card", title: "Paguei a fatura do cartão", text: "As compras já contam como gasto." },
];
const IN: Option[] = [
  { value: "mine", title: "Renda minha", text: "Salário, rendimento, provento ou venda." },
  {
    value: "refund",
    title: "Devolução ou acerto",
    text: "Reembolso, estorno ou alguém que te devia pagou.",
  },
  {
    value: "moved",
    title: "Veio de outra conta minha",
    text: "Saque da corretora, resgate, transferência ou dinheiro emprestado. Não é renda nova.",
  },
];
const CARD_IN: Option[] = [
  { value: "mine", title: "Estorno ou crédito", text: "Diminui o gasto da categoria." },
  { value: "refund", title: "Devolução de uma compra", text: "Ligue à compra que voltou." },
  { value: "moved", title: "Pagamento da fatura", text: "Diga de que conta saiu." },
];

/** O que cabe escolher: do cartão não sai dinheiro para outra conta. */
export function purposesFor(direction: "in" | "out", isCard: boolean): Option[] {
  if (direction === "in") return isCard ? CARD_IN : IN;
  return isCard ? OUT.filter((o) => ["mine", "people", "owed"].includes(o.value)) : OUT;
}

/** A primeira pergunta do lançamento: a resposta decide o que a janela mostra. */
export function PurposeField({
  options,
  value,
  onChange,
}: {
  options: Option[];
  value: Purpose;
  onChange: (value: Purpose) => void;
}) {
  const name = useId();
  return (
    <fieldset className="min-w-0">
      <legend className="mb-2 font-semibold">O que é este dinheiro?</legend>
      <div className="grid gap-2 sm:grid-cols-2">
        {options.map((option) => (
          <label
            key={option.value}
            className={`has-focus-visible:outline-brand flex min-h-11 cursor-pointer items-start gap-3 rounded-xl border p-3 text-sm has-focus-visible:outline-2 ${
              option.value === value ? "border-brand bg-mist" : "border-line hover:bg-mist"
            }`}
          >
            <input
              type="radio"
              name={name}
              value={option.value}
              checked={option.value === value}
              onChange={() => onChange(option.value)}
              className="accent-brand mt-0.5 size-4 shrink-0"
            />
            <span className="min-w-0">
              <span className="block font-semibold">{option.title}</span>
              <span className="text-muted block">{option.text}</span>
            </span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}

const NEW = "new";

/** A outra ponta do dinheiro que só mudou de lugar, ou o cartão da fatura paga. */
export function MoveField({
  draft,
  accounts,
  neutral,
  subcategories,
  onReload,
  onCategory,
  set,
}: {
  draft: Draft;
  /** Da mesma moeda, sem a do próprio lançamento. */
  accounts: api.FinanceAccount[];
  /** As categorias fora dos totais: caixinha, investimentos e as que a pessoa criar. */
  neutral: FinanceCategory[];
  subcategories: api.Subcategory[];
  /** Relê as listas depois de criar. */
  onReload: () => Promise<void>;
  /** Relê também as categorias. */
  onCategory: () => Promise<void>;
  set: (patch: Partial<Draft>) => void;
}) {
  const key = useId();
  const out = draft.direction === "out";
  const card = draft.purpose === "card";
  const options = accounts.filter((a) =>
    card ? a.kind === "credit_card" : a.kind !== "credit_card",
  );
  const [creating, setCreating] = useState(false);
  const value = draft.move_to ? `account:${draft.move_to}` : draft.category_id;
  return (
    <div className="flex flex-col gap-2 text-sm">
      <label className={LABEL}>
        {card ? "Qual cartão?" : out ? "Para onde foi?" : "De onde veio?"}
        <select
          value={value}
          onChange={(e) => {
            if (e.target.value === NEW) return setCreating(true);
            const [kind, id] = e.target.value.split("account:");
            set(
              id === undefined
                ? { move_to: "", category_id: kind, subcategory_id: "" }
                : { move_to: id, category_id: "", subcategory_id: "" },
            );
          }}
          aria-describedby={`${key}-ajuda`}
          className={FIELD}
        >
          <option value="">Escolha</option>
          {options.length > 0 && (
            <optgroup label={card ? "Cartões" : "Suas contas"}>
              {options.map((a) => (
                <option key={a.id} value={`account:${a.id}`}>
                  {a.name}
                </option>
              ))}
            </optgroup>
          )}
          {!card && (
            <optgroup label="Categorias que não contam como gasto nem renda">
              {neutral.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
              <option value={OWN_MONEY}>Caixinha, investimento ou conta fora do app</option>
              <option value={NEW}>+ Nova categoria de investimento</option>
            </optgroup>
          )}
        </select>
      </label>
      {creating && (
        <NewNeutral
          onCreated={async (id) => {
            await onCategory();
            set({ move_to: "", category_id: id, subcategory_id: "" });
            setCreating(false);
          }}
          onCancel={() => setCreating(false)}
        />
      )}
      {!card && !draft.move_to && draft.category_id !== "" && draft.category_id !== OWN_MONEY && (
        <SubcategoryField
          category={draft.category_id}
          value={draft.subcategory_id}
          options={subcategories}
          onChange={(id) => set({ subcategory_id: id })}
          onCreated={onReload}
        />
      )}
      <p id={`${key}-ajuda`} className={NOTICE}>
        {card
          ? options.length === 0
            ? "Nenhum cartão cadastrado nesta moeda. Sem as compras do cartão no app, deixe como gasto seu: é ele que conta."
            : "Escolha isto só se as compras desse cartão estão no app. Se não estão, deixe como gasto seu, e separe dali a compra que quiser."
          : draft.move_to
            ? "Se o outro lado já veio no extrato, os dois são ligados. Se não veio, ele é criado ao salvar."
            : out
              ? "O dinheiro continua seu: não entra nos gastos do mês."
              : "O dinheiro já era seu. O rendimento conta quando cai lá, não quando você saca."}
      </p>
    </div>
  );
}

/** Cria ali mesmo uma categoria que já nasce fora dos gastos e da renda. */
function NewNeutral({
  onCreated,
  onCancel,
}: {
  onCreated: (id: string) => Promise<void>;
  onCancel: () => void;
}) {
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function create() {
    if (!name.trim() || busy) return;
    setBusy(true);
    setError(null);
    try {
      const { id } = await api.createFinanceCategory("expense", name.trim());
      await api.setFinanceCategoryNeutral(id, true);
      await onCreated(id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu certo.");
      setBusy(false);
    }
  }
  return (
    <div className="flex flex-col gap-1.5">
      <label className={LABEL}>
        Nome da categoria
        <input
          autoFocus
          value={name}
          maxLength={40}
          placeholder="Renda fixa"
          onChange={(e) => setName(e.target.value)}
          onKeyDown={(event) => {
            if (event.key !== "Enter") return;
            event.preventDefault(); // não envia o formulário de fora
            void create();
          }}
          className={FIELD}
        />
      </label>
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          disabled={busy || name.trim() === ""}
          onClick={() => void create()}
          className={BTN_SECONDARY}
        >
          Criar
        </button>
        <button type="button" onClick={onCancel} className={ROW_LINK}>
          Cancelar
        </button>
      </div>
      <p role="alert" className="text-loss text-sm empty:hidden">
        {error ?? ""}
      </p>
    </div>
  );
}
