"use client";

import Link from "next/link";
import { useCallback, useState } from "react";

import { LoadError } from "@/components/load-error";
import { Modal } from "@/components/modal";
import { BTN_PRIMARY, BTN_SECONDARY, CARD, CARD_TITLE, FIELD, ROW_LINK } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { type Choice, choicesFor, type IncomeCard, incomeCards } from "@/lib/by-income";
import { subtractMoney, sumMoney, toCents } from "@/lib/decimal";
import type { FinanceCategory } from "@/lib/finance";
import { formatDate, formatMoney, formatMonthLong } from "@/lib/format";
import { count } from "@/lib/plural";
import { whenFree } from "@/lib/when-free";

import { EntriesSwitch, type EntriesView } from "./entries-switch";
import { OrderForm } from "./month-path";

type Money = (value: string) => string;
type Open = { kind: "order" } | { kind: "choose"; card: IncomeCard };

/** Conciliar por renda: cada entrada do mês, o que ela pagou e o que ainda falta conferir. */
export function IncomeTab({
  month,
  accounts,
  categories,
  hidden,
  onView,
}: {
  month: string;
  accounts: api.FinanceAccount[];
  categories: FinanceCategory[];
  hidden: boolean;
  onView: (view: EntriesView) => void;
}) {
  const load = useCallback(() => whenFree(() => api.getFunding(month)), [month]);
  const { state, reload } = useResource(load);
  const [open, setOpen] = useState<Open | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<{ ok: boolean; text: string } | null>(null);
  const money: Money = (value) => formatMoney(value, "BRL", hidden);

  async function save(action: () => Promise<void>, text: string) {
    setBusy(true);
    setNotice(null);
    try {
      await action();
      await reload();
      setOpen(null);
      setNotice({ ok: true, text });
    } catch (err) {
      setNotice({ ok: false, text: err instanceof Error ? err.message : "Não deu certo." });
    } finally {
      setBusy(false);
    }
  }

  const names = new Map(categories.map((c) => [c.id, c.name]));
  const data = state.kind === "ready" ? state.data : null;
  const cards = data
    ? incomeCards(data, {
        cards: new Map(
          accounts.filter((a) => a.kind === "credit_card").map((a) => [a.id, a.name] as const),
        ),
        categories: names,
      })
    : [];
  const used = new Set(data?.flows.map((f) => f.source_category_id));
  const shown = data?.order.filter((id) => used.has(id)) ?? [];
  const message = (
    <p
      role={notice?.ok === false ? "alert" : "status"}
      className={`text-sm empty:hidden ${notice?.ok === false ? "text-loss" : "text-gain"}`}
    >
      {notice?.text ?? ""}
    </p>
  );

  return (
    <div className="flex flex-col gap-4">
      <EntriesSwitch view="incomes" onView={onView} />
      <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-1">
        <p className="text-muted min-w-0 flex-1 basis-72 text-sm">
          O que cada entrada pagou no mês. O app distribui sozinho: primeiro os resgates, depois as
          rendas, na sua ordem. Onde foi diferente, escolha os gastos. Só diz de onde saiu o
          dinheiro: saldo, renda e gasto não mudam.
        </p>
        {shown.length > 1 && (
          <button type="button" onClick={() => setOpen({ kind: "order" })} className={ROW_LINK}>
            Mudar a ordem
          </button>
        )}
      </div>
      {open === null && message}
      {state.kind === "loading" && (
        <div role="status" className="bg-surface h-72 animate-pulse rounded-2xl">
          <span className="sr-only">Montando as rendas do mês…</span>
        </div>
      )}
      {state.kind === "error" && <LoadError message={state.message} onRetry={reload} />}
      {data && cards.length === 0 && (
        <p className="text-muted text-sm">
          Nenhuma entrada nem gasto em reais em {formatMonthLong(month)}.
        </p>
      )}
      {data && some(data.later) && (
        <p className="bg-mist rounded-2xl p-4 text-sm">
          Guarde <strong className="font-semibold">{money(data.later)}</strong> para as próximas
          faturas: são compras no cartão deste mês que você paga depois.{" "}
          <Link
            href="/financas?aba=cartoes"
            className="text-brand font-medium underline-offset-2 hover:underline"
          >
            Ver as faturas
          </Link>
        </p>
      )}
      <ul className="grid items-start gap-4 lg:grid-cols-2">
        {cards.map((card) => (
          <li key={card.key} className="min-w-0">
            <Income
              card={card}
              money={money}
              busy={busy}
              onConfirm={() =>
                void save(
                  () => api.attachExpenses(card.key, card.open),
                  `${count(card.open.length, "lançamento conferido", "lançamentos conferidos")} em ${card.name}.`,
                )
              }
              onChoose={() => {
                setNotice(null);
                setOpen({ kind: "choose", card });
              }}
            />
          </li>
        ))}
      </ul>
      {cards.length > 0 && (
        <p className="text-muted text-xs">
          A compra no cartão aparece no mês em que a fatura vence, que é quando o dinheiro sai.
        </p>
      )}

      <Modal
        open={open?.kind === "order"}
        onClose={() => setOpen(null)}
        title="Que renda paga primeiro?"
      >
        {open?.kind === "order" && data && (
          <OrderForm
            order={data.order}
            shown={shown}
            names={names}
            onDone={async () => {
              await reload();
              setOpen(null);
            }}
          />
        )}
      </Modal>
      <Modal
        open={open?.kind === "choose"}
        onClose={() => setOpen(null)}
        title={open?.kind === "choose" ? `O que ${open.card.name} pagou?` : ""}
      >
        {open?.kind === "choose" && data && (
          <div className="flex flex-col gap-4">
            {message}
            <ExpensePicker
              choices={choicesFor(data, open.card.key)}
              // Da entrada do mês anterior, aqui só aparece uma parte: não há com o que comparar.
              available={open.card.kind === "earlier" ? null : open.card.total}
              money={money}
              hidden={hidden}
              busy={busy}
              onSave={(add, remove) =>
                save(
                  () => api.attachExpenses(open.card.key, add, remove),
                  `${open.card.name}: salvo.`,
                )
              }
            />
          </div>
        )}
      </Modal>
    </div>
  );
}

const some = (value: string) => toCents(value) !== BigInt(0);

export function Income({
  card,
  money,
  busy,
  onConfirm,
  onChoose,
}: {
  card: IncomeCard;
  money: Money;
  busy: boolean;
  onConfirm: () => void;
  onChoose: () => void;
}) {
  const id = `renda-${card.key}`;
  const parts = [
    some(card.spent) && `pagou ${money(card.spent)}`,
    some(card.stored) && `guardou ${money(card.stored)}`,
    some(card.left) && `ficou na conta ${money(card.left)}`,
  ].filter(Boolean);
  return (
    <section aria-labelledby={id} className={CARD}>
      <div>
        <div className="flex items-baseline justify-between gap-3">
          <h2 id={id} className={`${CARD_TITLE} min-w-0 break-words`}>
            {card.name}
          </h2>
          <span className="shrink-0 text-lg font-semibold tabular-nums">{money(card.total)}</span>
        </div>
        <p className="text-muted text-sm">
          {[
            card.date && formatDate(card.date),
            card.kind === "taken" && "tirado do que estava guardado",
            ...parts,
          ]
            .filter(Boolean)
            .join(" · ")}
        </p>
      </div>
      {card.kind === "had" && (
        <p className="text-muted text-sm">
          As entradas do mês não cobriram estes gastos. Se um deles saiu de uma renda, escolha-o no
          cartão dela.
        </p>
      )}
      {card.groups.length > 0 && (
        <ul className="divide-line divide-y text-sm">
          {card.groups.map((group) => (
            <li key={group.key}>
              {group.items.length === 1 ? (
                <Line item={group.items[0]} under={group.label} money={money} />
              ) : (
                <details>
                  <summary className="focus-visible:outline-brand flex min-h-11 cursor-pointer items-center py-2 focus-visible:outline-2">
                    <span className="min-w-0 flex-1 break-words">
                      <span className="font-medium">{group.label}</span>
                      <span className="text-muted">
                        {" "}
                        · {count(group.items.length, "lançamento")}
                      </span>
                    </span>
                    <span className="shrink-0 pl-3 font-semibold tabular-nums">
                      {money(group.amount)}
                    </span>
                  </summary>
                  <ul className="border-line mb-2 border-l pl-3">
                    {group.items.map((item) => (
                      <li key={item.id}>
                        <Line item={item} money={money} />
                      </li>
                    ))}
                  </ul>
                </details>
              )}
            </li>
          ))}
        </ul>
      )}
      {card.kind !== "had" && (
        <div className="flex flex-wrap items-center gap-2">
          {card.open.length > 0 && (
            <button type="button" disabled={busy} onClick={onConfirm} className={BTN_SECONDARY}>
              Está certo
              <span className="sr-only">
                : conferir {count(card.open.length, "lançamento")} de {card.name}
              </span>
            </button>
          )}
          <button type="button" disabled={busy} onClick={onChoose} className={BTN_SECONDARY}>
            Escolher gastos<span className="sr-only"> de {card.name}</span>
          </button>
          {card.done && <span className="text-gain text-sm font-medium">✓ Tudo conferido</span>}
        </div>
      )}
    </section>
  );
}

function Line({
  item,
  under,
  money,
}: {
  item: IncomeCard["groups"][number]["items"][number];
  /** O grupo, quando a linha está sozinha nele. */
  under?: string;
  money: Money;
}) {
  return (
    <div className="flex items-baseline justify-between gap-3 py-2">
      <span className="min-w-0 break-words">
        <span className="font-medium">{item.name}</span>
        <span className="text-muted block">
          {[formatDate(item.date), under, item.part && "só uma parte", item.chosen && "✓ conferido"]
            .filter(Boolean)
            .join(" · ")}
        </span>
      </span>
      <span className="shrink-0 font-semibold tabular-nums">{money(item.amount)}</span>
    </div>
  );
}

/** Marcar vários gastos de uma renda, com a soma contra o que ela trouxe. */
export function ExpensePicker({
  choices,
  available,
  money,
  hidden,
  busy,
  onSave,
}: {
  choices: Choice[];
  available: string | null;
  money: Money;
  hidden: boolean;
  busy: boolean;
  onSave: (add: string[], remove: string[]) => Promise<void>;
}) {
  const mine = choices.filter((c) => c.mine).map((c) => c.id);
  const [marked, setMarked] = useState<ReadonlySet<string>>(new Set(mine));
  const [query, setQuery] = useState("");
  const wanted = query.trim().toLowerCase();
  const shown = choices.filter((c) => c.name.toLowerCase().includes(wanted));
  const total = sumMoney(choices.filter((c) => marked.has(c.id)).map((c) => c.amount));
  const gap = available === null ? null : subtractMoney(available, total);
  if (choices.length === 0)
    return <p className="text-muted text-sm">Nenhum gasto neste mês para escolher.</p>;
  return (
    <form
      className="flex flex-col gap-4"
      onSubmit={(event) => {
        event.preventDefault();
        void onSave(
          [...marked].filter((id) => !mine.includes(id)),
          mine.filter((id) => !marked.has(id)),
        );
      }}
    >
      <input
        type="search"
        aria-label="Buscar um gasto"
        placeholder="Buscar um gasto"
        maxLength={60}
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        className={FIELD}
      />
      {shown.length === 0 && <p className="text-muted text-sm">Nenhum gasto com esse nome.</p>}
      <ul className="divide-line max-h-80 divide-y overflow-y-auto text-sm">
        {shown.map((choice) => (
          <li key={choice.id}>
            <label className="flex min-h-11 cursor-pointer items-center gap-3 py-2">
              <input
                type="checkbox"
                checked={marked.has(choice.id)}
                onChange={(e) => {
                  const next = new Set(marked);
                  if (e.target.checked) next.add(choice.id);
                  else next.delete(choice.id);
                  setMarked(next);
                }}
                className="accent-brand size-5 shrink-0"
              />
              <span className="min-w-0 flex-1 break-words">
                {choice.name}
                <span className="text-muted block">
                  {formatDate(choice.date)} · hoje sai de {choice.from}
                </span>
              </span>
              <span className="shrink-0 font-medium tabular-nums">{money(choice.amount)}</span>
            </label>
          </li>
        ))}
      </ul>
      <p role="status" className="text-sm">
        Marcados: <strong className="font-semibold">{money(total)}</strong>
        {available !== null && ` de ${money(available)}`}.{" "}
        {gap !== null &&
          !hidden &&
          gap.startsWith("-") &&
          `Passou ${money(gap.slice(1))}: o que passou segue no automático.`}
      </p>
      <button type="submit" disabled={busy} className={`${BTN_PRIMARY} self-start max-sm:w-full`}>
        {busy ? "Salvando…" : "Salvar"}
      </button>
    </form>
  );
}
