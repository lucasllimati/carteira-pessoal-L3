"use client";

import { useState } from "react";

import { ROW_LINK } from "@/components/ui";
import type { EntryFields, FinanceTransaction } from "@/lib/api";
import {
  cellValue,
  type ColumnId,
  type Context,
  isMoney,
  labelOf,
  linkText,
  readable,
  type Sort,
} from "@/lib/entry-columns";
import { entryOf } from "@/lib/entry-name";
import { MAX_REMINDER } from "@/lib/entry-reminders";
import { formatMoney } from "@/lib/format";
import type { Hint } from "@/lib/reconcile";
import { AUTO_WAY, WAY_CHOICES } from "@/lib/payment-ways";
import { parseTags, tagError } from "@/lib/tags";

import { CategoryOptions } from "./category-options";

const CONTROL =
  "hover:border-line focus-visible:outline-brand rounded-lg border border-transparent bg-transparent px-1.5 py-1 text-sm focus-visible:outline-2";
const WIDTH: Partial<Record<ColumnId, string>> = {
  name: "min-w-40 max-w-72",
  bank: "min-w-48 max-w-80",
  note: "min-w-40 max-w-72",
  link: "min-w-32 max-w-64",
  reminder: "min-w-36 max-w-64",
  account: "min-w-24 max-w-40",
};

/** A descrição fica à vista ao rolar para o lado; no celular tomaria a tela. */
const NAME_FIXED = "sm:sticky sm:left-11";
/** A linha de baixo do título é sombra: borda de tabela não acompanha o título fixo. */
const HEAD = "bg-surface sticky top-0 z-[2] shadow-[inset_0_-1px_0_var(--color-line)]";

/** O que fica parado precisa de fundo: o resto da linha passa por baixo. */
const fixedTone = (marked: boolean) => (marked ? "bg-mist" : "bg-surface group-hover:bg-mist");

/** "Abrir" também: com todas as colunas ligadas, ele ficaria fora da tela. */
const OPEN_FIXED = "sticky right-0 shadow-[inset_1px_0_0_var(--color-line)]";

/** O que o app acha que é, numa frase curta para a coluna. */
export function hintText(hint: Hint, accountName: (id: string) => string): string {
  if (hint.kind === "transfer") return `Transferência com ${accountName(hint.other.account_id)}`;
  if (hint.kind === "category") return hint.guess.name;
  return `Devolução de ${entryOf(hint.expense).name}`;
}

/**
 * Os lançamentos em colunas. Com a linha em foco: setas andam, espaço marca, Enter abre,
 * C confere e S aceita o que o app acha.
 */
export function EntryTable({
  items,
  columns,
  sort,
  onSort,
  context,
  hidden,
  busy,
  marked,
  onMark,
  onMarkAll,
  onOpen,
  onEdit,
  onRemind,
  hints,
  onAccept,
}: {
  items: FinanceTransaction[];
  columns: ColumnId[];
  sort: Sort;
  onSort: (sort: Sort) => void;
  context: Context;
  hidden: boolean;
  busy: boolean;
  marked: ReadonlySet<string>;
  /** `range`: do último clicado até este (Shift). */
  onMark: (id: string, range: boolean) => void;
  onMarkAll: () => void;
  /** `links`: já nas ligações dele. */
  onOpen: (id: string, links: boolean) => void;
  onEdit: (item: FinanceTransaction, patch: Partial<EntryFields>) => void;
  /** Escreveu o lembrete na linha; vazio tira. */
  onRemind: (item: FinanceTransaction, text: string) => void;
  /** Só em "Para resolver": a coluna "O app acha que é". */
  hints: ReadonlyMap<string, Hint> | null;
  onAccept: (item: FinanceTransaction, hint: Hint) => void;
}) {
  const accountName = (id: string) => context.accounts.get(id) ?? "outra conta";
  const all = items.length > 0 && items.every((item) => marked.has(item.id));

  function press(event: React.KeyboardEvent<HTMLTableRowElement>, item: FinanceTransaction) {
    // Num campo da linha, a tecla é do campo.
    if (event.target !== event.currentTarget || event.ctrlKey || event.metaKey || event.altKey)
      return;
    const row = event.currentTarget;
    const hint = hints?.get(item.id);
    const act: Record<string, () => void> = {
      ArrowDown: () => (row.nextElementSibling as HTMLElement | null)?.focus(),
      ArrowUp: () => (row.previousElementSibling as HTMLElement | null)?.focus(),
      " ": () => onMark(item.id, event.shiftKey),
      Enter: () => onOpen(item.id, false),
      c: () => !busy && onEdit(item, { reconciled: !item.reconciled }),
      s: () => hint && !busy && onAccept(item, hint),
    };
    const found = act[event.key.length === 1 ? event.key.toLowerCase() : event.key];
    if (!found) return;
    event.preventDefault();
    found();
  }

  return (
    <div className="flex flex-col gap-2">
      <div
        // `relative`: o texto só para leitor de tela rola junto, em vez de alargar a página.
        // A altura é a da tela: as duas barras de rolagem e os títulos ficam sempre à mão.
        className="bg-surface focus-visible:outline-brand relative max-h-[calc(100dvh-7rem)] scroll-pt-10 scroll-pr-24 overflow-auto rounded-2xl focus-visible:outline-2 sm:scroll-pl-80 print:max-h-none"
        role="region"
        aria-label="Tabela de lançamentos"
        tabIndex={0}
      >
        <table className="w-full text-sm">
          <caption className="sr-only">
            Lançamentos em colunas; toque num título para ordenar
          </caption>
          <thead className="text-muted text-left text-xs">
            <tr>
              <th scope="col" className={`${HEAD} left-0 z-[3] w-11 min-w-11 px-3 py-2`}>
                <input
                  type="checkbox"
                  aria-label={all ? "Desmarcar todos os da tela" : "Marcar todos os da tela"}
                  checked={all}
                  onChange={onMarkAll}
                  className="accent-brand size-4 align-middle"
                />
              </th>
              {hints && (
                <th scope="col" className={`${HEAD} min-w-40 px-2 py-2 font-medium`}>
                  O app acha que é
                </th>
              )}
              {columns.map((id) => {
                const on = sort.id === id;
                return (
                  <th
                    key={id}
                    scope="col"
                    aria-sort={on ? (sort.down ? "descending" : "ascending") : undefined}
                    className={`${HEAD} px-2 py-1 font-medium whitespace-nowrap ${id === "name" ? `${NAME_FIXED} sm:z-[3]` : ""} ${isMoney(id) ? "text-right" : ""}`}
                  >
                    <button
                      type="button"
                      onClick={() => onSort({ id, down: on ? !sort.down : id === "date" })}
                      className="hover:text-ink focus-visible:outline-brand min-h-8 rounded focus-visible:outline-2"
                    >
                      {labelOf(id)}
                      <span aria-hidden="true" className={on ? "ml-1" : "ml-1 opacity-0"}>
                        {sort.down ? "↓" : "↑"}
                      </span>
                    </button>
                  </th>
                );
              })}
              <th
                scope="col"
                className="bg-surface sticky top-0 right-0 z-[3] px-2 py-2 shadow-[inset_1px_-1px_0_var(--color-line)]"
              >
                <span className="sr-only">Abrir</span>
              </th>
            </tr>
          </thead>
          <tbody className="divide-line divide-y">
            {items.map((item) => {
              const { name } = entryOf(item);
              const hint = hints?.get(item.id);
              return (
                <tr
                  key={item.id}
                  tabIndex={0}
                  aria-label={name}
                  onKeyDown={(event) => press(event, item)}
                  className={`focus-visible:outline-brand group focus-visible:outline-2 focus-visible:-outline-offset-2 ${marked.has(item.id) ? "bg-mist" : "hover:bg-mist"}`}
                >
                  <td
                    className={`sticky left-0 z-[1] px-3 py-1.5 ${fixedTone(marked.has(item.id))}`}
                  >
                    <input
                      type="checkbox"
                      aria-label={`Marcar ${name}`}
                      checked={marked.has(item.id)}
                      onChange={(event) =>
                        onMark(item.id, (event.nativeEvent as MouseEvent).shiftKey === true)
                      }
                      className="accent-brand size-4 align-middle"
                    />
                  </td>
                  {hints && (
                    <td className="px-2 py-1.5">
                      {hint && (
                        <span className="flex items-center gap-2">
                          <span className="min-w-0 break-words">{hintText(hint, accountName)}</span>
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => onAccept(item, hint)}
                            className={ROW_LINK}
                          >
                            Sim<span className="sr-only"> ({name})</span>
                          </button>
                        </span>
                      )}
                    </td>
                  )}
                  {columns.map((id) => (
                    <td
                      key={id}
                      className={`px-2 py-1.5 break-words ${WIDTH[id] ?? ""} ${id === "name" ? `${NAME_FIXED} sm:z-[1] ${fixedTone(marked.has(item.id))}` : ""} ${isMoney(id) || id === "date" ? "whitespace-nowrap tabular-nums" : ""} ${isMoney(id) ? "text-right" : ""}`}
                    >
                      <Cell
                        id={id}
                        item={item}
                        name={name}
                        context={context}
                        hidden={hidden}
                        busy={busy}
                        onEdit={(patch) => onEdit(item, patch)}
                        onRemind={(text) => onRemind(item, text)}
                        onLinks={() => onOpen(item.id, true)}
                      />
                    </td>
                  ))}
                  <td
                    className={`${OPEN_FIXED} z-[1] px-1 py-1.5 ${fixedTone(marked.has(item.id))}`}
                  >
                    <button
                      type="button"
                      onClick={() => onOpen(item.id, false)}
                      className={ROW_LINK}
                    >
                      Abrir<span className="sr-only"> ({name})</span>
                    </button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="text-muted text-xs">
        Na linha em foco: ↑ e ↓ andam, espaço marca, Enter abre, C confere
        {hints && ", S aceita o que o app acha"}. Com Shift, marca do último até este.
      </p>
    </div>
  );
}

function Cell({
  id,
  item,
  name,
  context,
  hidden,
  busy,
  onEdit,
  onRemind,
  onLinks,
}: {
  id: ColumnId;
  item: FinanceTransaction;
  name: string;
  context: Context;
  hidden: boolean;
  busy: boolean;
  onEdit: (patch: Partial<EntryFields>) => void;
  onRemind: (text: string) => void;
  onLinks: () => void;
}) {
  const value = cellValue(id, item, context);
  if (id === "name")
    return (
      <TextCell
        label={`Nome de ${name}`}
        text={name}
        start={item.title ?? ""}
        placeholder={name}
        maxLength={80}
        busy={busy}
        strong
        onSave={(text) => onEdit({ title: text.trim() || null })}
      />
    );
  if (id === "tags")
    return (
      <TextCell
        label={`Etiquetas de ${name}`}
        text={value}
        start={value}
        placeholder="viagem, saúde"
        maxLength={200}
        busy={busy}
        check={(text) => tagError(parseTags(text))}
        onSave={(text) => onEdit({ tags: parseTags(text) })}
      />
    );
  if (id === "reminder")
    return (
      <TextCell
        label={`Lembrete de ${name}`}
        text={value}
        start={item.reminder ?? ""}
        placeholder="Dividir, decidir"
        maxLength={MAX_REMINDER}
        busy={busy}
        onSave={onRemind}
      />
    );
  if (id === "category" && item.transfer_id === null)
    return (
      <select
        aria-label={`Categoria de ${name}`}
        value={item.category_id ?? ""}
        disabled={busy}
        onChange={(event) =>
          onEdit({
            category_id: event.target.value || null,
            category_source: event.target.value ? "manual" : null,
            subcategory_id: null,
          })
        }
        className={`${CONTROL} w-36 ${item.category_id === null ? "text-warn-ink" : ""}`}
      >
        {/* Com a compra em várias categorias, a principal não pode ficar vazia. */}
        {(item.parts.length === 0 || item.category_id === null) && (
          <option value="">Escolher</option>
        )}
        <CategoryOptions
          categories={[...context.categories]}
          amount={item.amount}
          keep={item.category_id}
        />
      </select>
    );
  if (id === "subcategory" && item.category_id !== null) {
    const options = context.subcategories.filter((s) => s.category_id === item.category_id);
    if (options.length === 0) return <Empty />;
    return (
      <select
        aria-label={`Subcategoria de ${name}`}
        value={item.subcategory_id ?? ""}
        disabled={busy}
        onChange={(event) => onEdit({ subcategory_id: event.target.value || null })}
        className={`${CONTROL} w-36`}
      >
        <option value="">Nenhuma</option>
        {options.map((s) => (
          <option key={s.id} value={s.id}>
            {s.name}
          </option>
        ))}
      </select>
    );
  }
  if (id === "way" && item.transfer_id === null && context.ways?.get(item.id) !== "card")
    return (
      <select
        aria-label={`Forma de pagamento de ${name}`}
        value={item.paid_with ?? AUTO_WAY}
        disabled={busy}
        onChange={(event) =>
          onEdit({
            paid_with: WAY_CHOICES.find((c) => c.value === event.target.value)?.value ?? AUTO_WAY,
          })
        }
        className={`${CONTROL} w-40`}
      >
        <option value={AUTO_WAY}>
          {value && item.paid_with === null ? `${value} (automático)` : "Automático"}
        </option>
        {WAY_CHOICES.map((choice) => (
          <option key={choice.value} value={choice.value}>
            {choice.label}
          </option>
        ))}
      </select>
    );
  if (id === "checked" || id === "fixed")
    return (
      <input
        type="checkbox"
        aria-label={`${id === "checked" ? "Conferido" : "Gasto fixo"}: ${name}`}
        checked={value !== ""}
        disabled={busy}
        onChange={(event) =>
          onEdit(
            id === "checked"
              ? { reconciled: event.target.checked }
              : { is_fixed: event.target.checked },
          )
        }
        className="accent-brand size-4 align-middle"
      />
    );
  if (id === "link") {
    const links = context.links.get(item.id) ?? [];
    return (
      <button
        type="button"
        onClick={onLinks}
        className={`${CONTROL} text-left break-words ${links.length === 0 ? "text-muted" : "text-brand"}`}
      >
        {links.length === 0
          ? "Ligar"
          : links.map((link) => (
              <span key={link.other.id} className="block">
                {linkText(item, link, context)}
              </span>
            ))}
        <span className="sr-only"> ({name})</span>
      </button>
    );
  }
  if (value === "") return <Empty />;
  if (isMoney(id))
    return (
      <span className={id === "total" ? "font-semibold" : ""}>
        {!hidden && value.startsWith("-") && "-"}
        {!hidden && id === "total" && !value.startsWith("-") && "+"}
        {formatMoney(value.replace("-", ""), item.currency, hidden)}
        {id === "total" && (
          <span className="sr-only">{value.startsWith("-") ? " (saída)" : " (entrada)"}</span>
        )}
      </span>
    );
  return readable(id, value);
}

const Empty = () => (
  <span className="text-muted">
    <span aria-hidden="true">–</span>
    <span className="sr-only">vazio</span>
  </span>
);

/** Texto que vira campo no toque: Enter ou sair salva, Esc desiste. */
function TextCell({
  label,
  text,
  start,
  placeholder,
  maxLength,
  busy,
  strong = false,
  check = () => null,
  onSave,
}: {
  label: string;
  text: string;
  start: string;
  placeholder: string;
  maxLength: number;
  busy: boolean;
  strong?: boolean;
  check?: (text: string) => string | null;
  onSave: (text: string) => void;
}) {
  const [draft, setDraft] = useState<string | null>(null);
  if (draft === null)
    return (
      <button
        type="button"
        disabled={busy}
        onClick={() => setDraft(start)}
        className={`${CONTROL} max-w-full text-left break-words ${strong ? "font-medium" : ""}`}
      >
        {text || <Empty />}
        <span className="sr-only"> (mudar: {label})</span>
      </button>
    );
  const problem = check(draft);
  const finish = () => {
    if (problem) return;
    setDraft(null);
    if (draft.trim() !== start.trim()) onSave(draft);
  };
  return (
    <>
      <input
        autoFocus
        aria-label={label}
        aria-invalid={problem !== null}
        value={draft}
        placeholder={placeholder}
        maxLength={maxLength}
        onChange={(event) => setDraft(event.target.value)}
        onBlur={finish}
        onKeyDown={(event) => {
          if (event.key === "Enter") finish();
          if (event.key === "Escape") setDraft(null);
        }}
        className="border-line bg-bg focus-visible:outline-brand w-full min-w-36 rounded-lg border px-1.5 py-1 text-sm focus-visible:outline-2"
      />
      {problem && (
        <span role="alert" className="text-loss block text-xs">
          {problem}
        </span>
      )}
    </>
  );
}
