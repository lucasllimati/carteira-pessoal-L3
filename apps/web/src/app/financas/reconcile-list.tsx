"use client";

import { useId, useState } from "react";

import { Segmented } from "@/components/segmented";
import { ShowMore } from "@/components/show-more";
import {
  BTN_PRIMARY,
  BTN_SECONDARY,
  CARD,
  CARD_TITLE,
  FIELD,
  LABEL,
  SUBTITLE,
} from "@/components/ui";
import * as api from "@/lib/api";
import type { FinanceCategory } from "@/lib/finance";
import { formatDate, formatMoney } from "@/lib/format";
import { firstPage, limitFor, remaining, showMore } from "@/lib/paging";
import { count } from "@/lib/plural";
import {
  byCategory,
  filterTransactions,
  leftOf,
  missingOf,
  ownOf,
  type ReconcileFilter,
  suggestExpense,
  transferPair,
  whatIs,
} from "@/lib/reconcile";

import { ShareForm } from "./share-form";
import { PickOther, type Run } from "./reconcile-tab";

type Similar = { id: string; category: string; name: string; description: string };
type Common = { hidden: boolean; busy: boolean; run: Run };

/** Todas as transações do mês, sem separar por conta nem categoria, e o que falta resolver. */
export function AllTransactions({
  data,
  accounts,
  categories,
  ...common
}: {
  data: api.Reconciliation;
  accounts: api.FinanceAccount[];
  categories: FinanceCategory[];
} & Common) {
  const { busy, run } = common;
  const key = useId();
  const pending = new Set(data.pending);
  const [filter, setFilter] = useState<ReconcileFilter>({
    show: pending.size > 0 ? "pending" : "all",
    account: "",
    search: "",
  });
  const [order, setOrder] = useState<"category" | "date">("category");
  const scope = `${order}|${filter.show}|${filter.account}|${filter.search}`;
  const [paging, setPaging] = useState(() => firstPage(scope));
  // Depois de uma categoria, a oferta de usar a mesma nas parecidas.
  const [similar, setSimilar] = useState<Similar | null>(null);
  const [changed, setChanged] = useState<number | null>(null);
  const total = data.transactions.length;
  const done = total - pending.size;
  const byId = new Map(categories.map((c) => [c.id, c]));
  const matching = filterTransactions(data.transactions, pending, filter);
  const groups = byCategory(matching, byId);
  const found = order === "category" ? groups.flatMap((group) => group.items) : matching;
  // O total é da categoria inteira, também quando a lista mostra só o começo dela.
  const groupInfo = new Map(
    groups.map(({ name, items, totals }) => [
      name,
      [
        count(items.length, "transação", "transações"),
        ...totals.map((t) => formatMoney(t.total, t.currency, common.hidden)),
      ].join(" · "),
    ]),
  );
  const shown = found.slice(0, limitFor(paging, scope));
  const left = remaining(found.length, shown.length);
  const used = accounts.filter((a) => data.transactions.some((t) => t.account_id === a.id));

  const row = (item: api.FinanceTransaction) => (
    <TransactionRow
      // Resolvida ou dividida, a linha volta ao começo.
      key={`${item.id}-${pending.has(item.id)}-${item.own_share}`}
      item={item}
      what={whatIs(item, pending, byId)}
      account={accounts.find((a) => a.id === item.account_id)}
      pair={transferPair(item, data.transactions)}
      candidates={item.amount.startsWith("-") ? data.incomes : data.expenses}
      categories={categories}
      onCategory={(category) => {
        setChanged(null);
        setSimilar({
          id: item.id,
          category,
          name: byId.get(category)?.name ?? "",
          description: item.description,
        });
      }}
      {...common}
    />
  );

  return (
    <section aria-labelledby={key} className={CARD}>
      <div>
        <h2 id={key} className={CARD_TITLE}>
          Todas as transações
        </h2>
        <p className={SUBTITLE}>
          De todas as contas e cartões. Diga o que é cada uma: renda, gasto, reembolso ou dinheiro
          seu mudando de lugar.
        </p>
      </div>
      {total === 0 ? (
        <p className="text-muted text-sm">
          Nenhuma transação neste mês. Importe o extrato em Configurar → Importar extrato.
        </p>
      ) : (
        <>
          <div className="flex flex-col gap-2">
            <p role="status" className="text-sm font-medium">
              {pending.size === 0
                ? "Tudo conciliado neste mês."
                : `${done} de ${count(total, "transação resolvida", "transações resolvidas")}`}
            </p>
            <div aria-hidden="true" className="bg-mist h-2 overflow-hidden rounded-full">
              <div
                className="bg-brand h-full rounded-full"
                style={{ width: `${(done / total) * 100}%` }}
              />
            </div>
          </div>
          <Segmented
            label="Quais transações mostrar"
            value={filter.show}
            onChange={(show) => setFilter({ ...filter, show })}
            options={[
              { value: "pending", label: "Falta resolver", count: pending.size },
              { value: "in", label: "Entradas" },
              { value: "out", label: "Saídas" },
              { value: "all", label: "Todas" },
            ]}
          />
          <div className="flex flex-wrap gap-3">
            <div className="w-full sm:w-44">
              <label htmlFor={`${key}-ordem`} className={LABEL}>
                Separar por
              </label>
              <select
                id={`${key}-ordem`}
                value={order}
                onChange={(e) => setOrder(e.target.value === "date" ? "date" : "category")}
                className={FIELD}
              >
                <option value="category">Categoria</option>
                <option value="date">Data</option>
              </select>
            </div>
            {used.length > 1 && (
              <div className="w-full sm:w-56">
                <label htmlFor={`${key}-conta`} className={LABEL}>
                  Conta ou cartão
                </label>
                <select
                  id={`${key}-conta`}
                  value={filter.account}
                  onChange={(e) => setFilter({ ...filter, account: e.target.value })}
                  className={FIELD}
                >
                  <option value="">Todas</option>
                  {used.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.name}
                    </option>
                  ))}
                </select>
              </div>
            )}
            <div className="w-full sm:w-64">
              <label htmlFor={`${key}-busca`} className={LABEL}>
                Buscar
              </label>
              <input
                id={`${key}-busca`}
                type="search"
                value={filter.search}
                onChange={(e) => setFilter({ ...filter, search: e.target.value })}
                placeholder="Nome ou valor"
                className={FIELD}
              />
            </div>
          </div>
          {similar && (
            <div className="bg-mist flex flex-wrap items-center gap-3 rounded-xl p-4 text-sm">
              <p className="min-w-0 flex-1 basis-64 break-words">
                Usar <strong className="font-semibold">{similar.name}</strong> em todas as parecidas
                com “{similar.description}”, agora e nos próximos extratos?
              </p>
              <button
                type="button"
                disabled={busy}
                onClick={() =>
                  void run(async () => {
                    const done = await api.createRuleFrom(similar.id, similar.category);
                    setChanged(done.recategorized);
                    setSimilar(null);
                  })
                }
                className={BTN_PRIMARY}
              >
                Usar nas parecidas
              </button>
              <button type="button" onClick={() => setSimilar(null)} className={BTN_SECONDARY}>
                Só nesta
              </button>
            </div>
          )}
          <p role="status" className="text-muted text-sm empty:hidden">
            {changed === null
              ? ""
              : `Regra criada: ${count(changed, "transação parecida também mudou", "transações parecidas também mudaram")}.`}
          </p>
          {shown.length === 0 ? (
            <p className="text-muted text-sm">
              {filter.show === "pending" && filter.account === "" && filter.search.trim() === ""
                ? "Nada para resolver aqui."
                : "Nenhuma transação com esses filtros."}
            </p>
          ) : (
            <div className="flex flex-col gap-6">
              {(order === "category" ? byCategory(shown, byId) : [{ name: "", items: shown }]).map(
                (group) => (
                  <div key={group.name}>
                    {group.name !== "" && (
                      <div className="border-line flex items-baseline justify-between gap-4 border-b pb-2">
                        <h3 className="min-w-0 font-semibold break-words">{group.name}</h3>
                        <p className="text-muted shrink-0 text-right text-sm tabular-nums">
                          {groupInfo.get(group.name)}
                        </p>
                      </div>
                    )}
                    <ul className={`divide-line divide-y ${group.name === "" ? "" : "pt-3"}`}>
                      {group.items.map(row)}
                    </ul>
                  </div>
                ),
              )}
            </div>
          )}
          {left > 0 && (
            <ShowMore remaining={left} onClick={() => setPaging(showMore(paging, scope))} />
          )}
        </>
      )}
    </section>
  );
}

function TransactionRow({
  item,
  what,
  account,
  pair,
  candidates,
  categories,
  onCategory,
  hidden,
  busy,
  run,
}: {
  item: api.FinanceTransaction;
  /** `null`: falta dizer o que é. */
  what: string | null;
  account: api.FinanceAccount | undefined;
  pair: api.FinanceTransaction | null;
  candidates: api.FinanceTransaction[];
  categories: FinanceCategory[];
  onCategory: (category: string) => void;
} & Common) {
  const [open, setOpen] = useState(what === null);
  const out = item.amount.startsWith("-");
  const money = (value: string) => formatMoney(value, item.currency, hidden);
  return (
    <li className="flex flex-col gap-3 py-4 first:pt-0 last:pb-0">
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0">
          <p className="font-medium break-words">{item.description}</p>
          <p className="text-muted text-sm">
            {formatDate(item.posted_on)}
            {account && ` · ${account.name}`}
          </p>
          <p className={`text-sm ${what === null ? "text-warn-ink font-medium" : "text-muted"}`}>
            {what ?? "Falta dizer o que é"}
          </p>
          {item.own_share !== null && (
            <p className="text-muted text-sm">
              Dividido: sua parte é {money(ownOf(item))}
              {missingOf(item) !== "0.00" && `; falta receber ${money(missingOf(item))}`}
            </p>
          )}
          {item.own_share === null && item.reimbursed !== "0.00" && (
            <p className="text-muted text-sm">
              {out
                ? `${money(item.reimbursed)} devolvidos: sua parte é ${money(leftOf(item))}`
                : `${money(item.reimbursed)} devolveram um gasto; sobram ${money(leftOf(item))}`}
            </p>
          )}
        </div>
        <div className="flex shrink-0 flex-col items-end gap-1">
          <p className={`font-semibold tabular-nums ${out ? "" : "text-gain"}`}>
            {hidden
              ? money(item.amount)
              : `${out ? "−" : "+"}${money(item.amount.replace("-", ""))}`}
          </p>
          {what !== null &&
            (item.transfer_id ? (
              <button
                type="button"
                disabled={busy}
                onClick={() => void run(() => api.unlinkTransfer(item.transfer_id ?? ""))}
                className="text-brand focus-visible:outline-brand min-h-11 text-sm font-medium hover:underline focus-visible:outline-2 sm:min-h-8"
              >
                Não é transferência<span className="sr-only"> ({item.description})</span>
              </button>
            ) : (
              <button
                type="button"
                aria-expanded={open}
                onClick={() => setOpen(!open)}
                className="text-brand focus-visible:outline-brand min-h-11 text-sm font-medium hover:underline focus-visible:outline-2 sm:min-h-8"
              >
                {open ? "Fechar" : "Mudar"}
                <span className="sr-only"> ({item.description})</span>
              </button>
            ))}
        </div>
      </div>
      {open && !item.transfer_id && (
        <Answers
          item={item}
          isCard={account?.kind === "credit_card"}
          pair={pair}
          candidates={candidates}
          categories={categories}
          onCategory={onCategory}
          hidden={hidden}
          busy={busy}
          run={run}
        />
      )}
    </li>
  );
}

function Answers({
  item,
  isCard,
  pair,
  candidates,
  categories,
  onCategory,
  hidden,
  busy,
  run,
}: {
  item: api.FinanceTransaction;
  isCard: boolean;
  pair: api.FinanceTransaction | null;
  candidates: api.FinanceTransaction[];
  categories: FinanceCategory[];
  onCategory: (category: string) => void;
} & Common) {
  const [panel, setPanel] = useState<"link" | "share" | null>(null);
  const suggested = pair === null ? suggestExpense(item, candidates) : null;
  const out = item.amount.startsWith("-");
  // No cartão, o que entra é estorno: abate a categoria do gasto.
  const asExpense = out || isCard;
  const options = categories.filter(
    (c) => c.kind === (asExpense ? "expense" : "income") && !c.neutral,
  );
  const current = options.some((c) => c.id === item.category_id) ? (item.category_id ?? "") : "";
  const ask = out
    ? "É gasto: escolha a categoria"
    : isCard
      ? "É estorno: escolha a categoria"
      : "É renda: escolha a origem";
  const categorize = (category: string) =>
    run(async () => {
      await api.categorizeFinanceTransaction(item.id, { category_id: category });
      onCategory(category);
    });
  const spoken = <span className="sr-only"> ({item.description})</span>;
  return (
    <>
      <div className="flex flex-wrap items-center gap-2">
        <select
          aria-label={`${ask} (${item.description})`}
          value={current}
          disabled={busy}
          onChange={(e) => void categorize(e.target.value)}
          className={`${FIELD} sm:w-64`}
        >
          <option value="" disabled>
            {ask}
          </option>
          {options.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>
        {leftOf(item) !== "0.00" && (
          <button
            type="button"
            disabled={busy}
            aria-expanded={panel === "link"}
            onClick={() => setPanel(panel === "link" ? null : "link")}
            className={BTN_SECONDARY}
          >
            {out ? "Me devolveram" : "É reembolso"}
            {spoken}
          </button>
        )}
        {out && (
          <button
            type="button"
            disabled={busy}
            aria-expanded={panel === "share"}
            onClick={() => setPanel(panel === "share" ? null : "share")}
            className={BTN_SECONDARY}
          >
            Dividi com alguém
            {spoken}
          </button>
        )}
        {!isCard && (
          <button
            type="button"
            disabled={busy}
            onClick={() => void run(() => api.markOwnMoney(item.id))}
            className={BTN_SECONDARY}
          >
            {out ? "Guardei na caixinha" : "É dinheiro meu que voltou"}
            {spoken}
          </button>
        )}
        {pair && (
          <button
            type="button"
            disabled={busy}
            onClick={() =>
              void run(() =>
                out ? api.linkTransfer(item.id, pair.id) : api.linkTransfer(pair.id, item.id),
              )
            }
            className={BTN_SECONDARY}
          >
            É transferência: {out ? "foi para" : "veio de"} “{pair.description}”{spoken}
          </button>
        )}
      </div>
      {suggested && (
        <p className="flex flex-wrap items-center gap-x-3 gap-y-2 text-sm">
          <span className="min-w-0 break-words">
            Parece reembolso de “{suggested.description}”, {formatDate(suggested.posted_on)},{" "}
            {formatMoney(suggested.amount.replace("-", ""), suggested.currency, hidden)}.
          </span>
          <button
            type="button"
            disabled={busy}
            onClick={() => void run(() => api.linkReimbursement(suggested.id, item.id, null))}
            className={BTN_SECONDARY}
          >
            Sim, ligar
            {spoken}
          </button>
        </p>
      )}
      {panel === "share" && (
        <ShareForm
          item={item}
          hidden={hidden}
          busy={busy}
          onSave={(own) => void run(() => api.shareExpense(item.id, own))}
        />
      )}
      {panel === "link" && (
        <PickOther
          item={item}
          candidates={candidates}
          hidden={hidden}
          busy={busy}
          onLink={(other, amount) =>
            void run(() =>
              out
                ? api.linkReimbursement(item.id, other, amount)
                : api.linkReimbursement(other, item.id, amount),
            )
          }
        />
      )}
    </>
  );
}
