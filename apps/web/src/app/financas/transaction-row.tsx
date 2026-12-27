"use client";

import { useId, useState } from "react";

import { ROW_LINK } from "@/components/ui";
import * as api from "@/lib/api";
import { entryOf } from "@/lib/entry-name";
import type { FinanceCategory } from "@/lib/finance";
import { formatMoney } from "@/lib/format";
import { count } from "@/lib/plural";
import { type Hint, leftOf, missingOf, ownOf } from "@/lib/reconcile";

import { CategoryOptions } from "./category-options";
import { acceptHint, HintNote } from "./hint-note";
import { SignedMoney } from "./signed-money";

const SMALL =
  "border-line bg-bg focus-visible:outline-brand rounded-xl border px-2 py-1 text-sm focus-visible:outline-2";

/** Uma linha de Lançamentos, igual em "Todos" e em "Para resolver" (que traz a pergunta). */
export function TransactionRow({
  item,
  account,
  categories,
  hidden,
  hint = null,
  fromBox = false,
  accountName,
  picked = null,
  onPick,
  onEdit,
  onChoose,
  onReload,
  onChanged,
}: {
  item: api.FinanceTransaction;
  account: string;
  categories: FinanceCategory[];
  hidden: boolean;
  /** O que o app acha que é, se falta resolver. */
  hint?: Hint | null;
  /** Pago com o que saiu da caixinha. */
  fromBox?: boolean;
  accountName: (id: string) => string;
  /** Marcado para mudar vários de uma vez; `null` fora desse modo. */
  picked?: boolean | null;
  onPick: () => void;
  onEdit: () => void;
  /** A pessoa escolheu a categoria: a linha não some antes da pergunta dos parecidos. */
  onChoose: () => void;
  /** Só a lista (categoria): a linha continua montada para oferecer "aplicar a parecidos". */
  onReload: () => Promise<void>;
  onChanged: () => Promise<void>;
}) {
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const [similar, setSimilar] = useState<string | null>(null);
  const selectId = useId();

  async function run(action: () => Promise<string | null>, after = onReload): Promise<void> {
    setBusy(true);
    setMessage(null);
    try {
      const text = await action();
      if (text) setMessage({ ok: true, text });
      await after();
    } catch (err) {
      setMessage({ ok: false, text: err instanceof Error ? err.message : "Não deu certo." });
    } finally {
      setBusy(false);
    }
  }

  const choose = (categoryId: string) =>
    run(async () => {
      onChoose();
      await api.categorizeFinanceTransaction(item.id, { category_id: categoryId || null });
      setSimilar(categoryId || null);
      return null;
    });

  const applySimilar = (categoryId: string) =>
    run(async () => {
      const result = await api.createRuleFrom(item.id, categoryId);
      setSimilar(null);
      return `Regra criada: ${count(result.recategorized, "lançamento parecido também mudou", "lançamentos parecidos também mudaram")}.`;
    });

  const { name, how } = entryOf(item);
  const sub = [
    how,
    account,
    item.installment && `parcela ${item.installment.number} de ${item.installment.total}`,
    item.parts.length > 0 && `em ${item.parts.length + 1} categorias`,
    fromBox && "pago com a caixinha",
    item.note,
    ...item.tags.map((tag) => `#${tag}`),
  ].filter(Boolean);
  return (
    <li className="flex flex-col gap-2 px-4 py-3 sm:px-5">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        {picked !== null && (
          <label className="-m-2 flex min-h-11 min-w-11 cursor-pointer items-center justify-center">
            <input
              type="checkbox"
              checked={picked}
              onChange={onPick}
              className="accent-brand size-5"
            />
            <span className="sr-only">Marcar {name}</span>
          </label>
        )}
        <div className="min-w-0 flex-1 basis-40">
          <p className="font-medium break-words">
            {name}
            {item.reconciled && (
              <span className="text-gain ml-1.5" title="Conferido">
                ✓<span className="sr-only"> conferido</span>
              </span>
            )}
          </p>
          <p className="text-muted text-sm break-words">{sub.join(" · ")}</p>
          {item.own_share !== null && (
            <p className="text-sm">
              Sua parte: {formatMoney(ownOf(item), item.currency, hidden)}
              {missingOf(item) !== "0.00" &&
                ` · falta receber ${formatMoney(missingOf(item), item.currency, hidden)}`}
            </p>
          )}
          {item.own_share === null && item.reimbursed !== "0.00" && (
            <p className="text-sm">
              {leftOf(item) === "0.00"
                ? "Devolução: não conta nos totais"
                : `${formatMoney(item.reimbursed, item.currency, hidden)} de devolução · contam ${formatMoney(leftOf(item), item.currency, hidden)}`}
            </p>
          )}
        </div>
        <p
          className={`shrink-0 font-semibold tabular-nums sm:order-last sm:w-32 sm:text-right ${item.amount.startsWith("-") ? "" : "text-gain"}`}
        >
          <SignedMoney item={item} hidden={hidden} />
        </p>
        {picked === null && (
          <div className="flex w-full items-center justify-between gap-2 sm:w-auto sm:justify-end">
            {item.transfer_id ? (
              <span className="bg-mist rounded-full px-3 py-1 text-xs font-medium">
                Transferência
              </span>
            ) : (
              <>
                <label htmlFor={selectId} className="sr-only">
                  Categoria de {name}
                </label>
                <select
                  id={selectId}
                  value={item.category_id ?? ""}
                  disabled={busy}
                  title={item.category_source === "rule" ? "Escolhida por uma regra" : undefined}
                  onChange={(e) => void choose(e.target.value)}
                  className={`${SMALL} w-52 max-w-full min-w-0 max-sm:min-h-11`}
                >
                  <option value="">Sem categoria</option>
                  <CategoryOptions categories={categories} />
                </select>
              </>
            )}
            <button type="button" onClick={onEdit} className={ROW_LINK}>
              Abrir
              <span className="sr-only"> ({name})</span>
            </button>
          </div>
        )}
      </div>
      {hint && picked === null && !similar && (
        <HintNote
          item={item}
          hint={hint}
          accountName={accountName}
          hidden={hidden}
          busy={busy}
          onYes={() =>
            void run(async () => {
              await acceptHint(item, hint);
              return null;
            }, onChanged)
          }
        />
      )}
      {item.category_source === "auto" && !similar && picked === null && (
        <p className="text-muted flex flex-wrap items-center gap-x-2 text-sm">
          <span>
            <span className="bg-mist text-ink rounded-full px-2 py-0.5 text-xs font-medium">
              automático
            </span>{" "}
            A categoria que você sempre usa aqui.
          </span>
          <button
            type="button"
            disabled={busy}
            onClick={() =>
              void run(async () => {
                await api.categorizeFinanceTransaction(item.id, { category_id: null });
                return "Voltou a ficar sem categoria.";
              })
            }
            className={ROW_LINK}
          >
            Desfazer<span className="sr-only"> a categoria de {name}</span>
          </button>
        </p>
      )}
      {similar && (
        <p className="flex flex-wrap items-center gap-2 text-sm sm:basis-full">
          <span className="text-muted">
            Usar esta categoria nos parecidos, agora e nos próximos?
          </span>
          <button
            type="button"
            disabled={busy}
            onClick={() => void applySimilar(similar)}
            className="text-brand font-medium hover:underline"
          >
            Aplicar a parecidos
          </button>
          <button
            type="button"
            onClick={() => setSimilar(null)}
            className="text-muted hover:underline"
          >
            Só este
          </button>
        </p>
      )}
      <p
        role="status"
        className={`text-sm empty:hidden sm:basis-full ${message?.ok === false ? "text-loss" : "text-muted"}`}
      >
        {message?.text ?? ""}
      </p>
    </li>
  );
}
