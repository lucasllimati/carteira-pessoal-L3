"use client";

import Link from "next/link";
import { useCallback, useState } from "react";

import { LoadError } from "@/components/load-error";
import { Modal } from "@/components/modal";
import { BTN_PRIMARY, BTN_SECONDARY, FIELD, ROW_ACTION, ROW_LINK } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import {
  type Choice,
  choicesFor,
  type IncomeCard,
  incomeCards,
  type IncomeGroup,
  incomeGroups,
  totalsOf,
} from "@/lib/by-income";
import { subtractMoney, sumMoney, toCents } from "@/lib/decimal";
import type { FinanceCategory } from "@/lib/finance";
import { formatDate, formatMoney, formatMonthLong } from "@/lib/format";
import { count } from "@/lib/plural";
import { whenFree } from "@/lib/when-free";

import { EntriesSwitch, type EntriesView } from "./entries-switch";
import { OrderForm } from "./month-path";

type Money = (value: string) => string;
type Open = { kind: "order" } | { kind: "choose"; card: IncomeCard };

/** Conciliar por renda: as entradas do mês numa lista, cada uma se abre no que pagou. */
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
  const groups = incomeGroups(cards, names);
  const totals = totalsOf(cards.filter((c) => c.kind === "income" || c.kind === "taken"));
  const waiting = cards.filter((c) => c.open.length > 0);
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
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
        <p className="text-muted min-w-0 flex-1 basis-72 text-sm">
          De onde saiu o dinheiro de cada gasto. Toque numa entrada para ver ou trocar.
        </p>
        <div className="flex flex-wrap items-center gap-x-2">
          {shown.length > 1 && (
            <button type="button" onClick={() => setOpen({ kind: "order" })} className={ROW_LINK}>
              Mudar a ordem
            </button>
          )}
          {waiting.length > 0 && (
            <button
              type="button"
              disabled={busy}
              onClick={() =>
                void save(async () => {
                  // Uma de cada vez: cada gravação refaz a divisão do mês.
                  for (const card of waiting) await api.attachExpenses(card.key, card.open);
                }, "Tudo conferido neste mês.")
              }
              className={BTN_SECONDARY}
            >
              {busy ? "Salvando…" : "Está tudo certo"}
            </button>
          )}
        </div>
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
      {data && cards.length > 0 && (
        <section aria-label="Entradas do mês" className="bg-surface rounded-2xl">
          <dl className="border-line grid grid-cols-2 gap-x-4 gap-y-3 border-b p-4 sm:grid-cols-4 sm:px-6">
            {(
              [
                ["Entrou, com resgates", totals.total],
                ["Pagou gastos", totals.spent],
                ["Guardou", totals.stored],
                ["Ficou na conta", totals.left],
              ] as const
            ).map(([label, value]) => (
              <div key={label}>
                <dt className="text-muted text-xs">{label}</dt>
                <dd className="font-semibold tabular-nums">{money(value)}</dd>
              </div>
            ))}
          </dl>
          <ul className="divide-line divide-y px-4 sm:px-6">
            {groups.map((group) => (
              <li key={group.key}>
                <Group
                  group={group}
                  money={money}
                  busy={busy}
                  onConfirm={(card) =>
                    void save(
                      () => api.attachExpenses(card.key, card.open),
                      `${count(card.open.length, "lançamento conferido", "lançamentos conferidos")} em ${card.name}.`,
                    )
                  }
                  onChoose={(card) => {
                    setNotice(null);
                    setOpen({ kind: "choose", card });
                  }}
                />
              </li>
            ))}
          </ul>
          {some(data.later) && (
            <p className="border-line border-t p-4 text-sm sm:px-6">
              Guarde <strong className="font-semibold">{money(data.later)}</strong> para as próximas
              faturas.{" "}
              <Link
                href="/financas?aba=cartoes"
                className="text-brand font-medium underline-offset-2 hover:underline"
              >
                Ver as faturas
              </Link>
            </p>
          )}
        </section>
      )}
      {cards.length > 0 && (
        <details className="text-muted text-sm">
          <summary className="text-brand focus-visible:outline-brand flex cursor-pointer items-center py-2 font-medium focus-visible:outline-2">
            Como o app divide
          </summary>
          <p>
            Primeiro os resgates, depois as rendas, na sua ordem. Onde foi diferente, use Escolher
            gastos. Isso só diz de onde saiu o dinheiro: saldo, renda e gasto não mudam. A compra no
            cartão aparece no mês em que a fatura vence, que é quando o dinheiro sai.
          </p>
        </details>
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
        wide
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

type Actions = {
  money: Money;
  busy: boolean;
  onConfirm: (card: IncomeCard) => void;
  onChoose: (card: IncomeCard) => void;
};

const SUMMARY =
  "focus-visible:outline-brand hover:bg-mist -mx-2 flex min-h-14 cursor-pointer items-center rounded-lg px-2 py-2 focus-visible:outline-2";

/** Para onde foi: um destino só pelo nome; vários, as somas. */
function wentTo(sums: Pick<IncomeCard, "spent" | "stored" | "left">, money: Money, only?: string) {
  if (only) return `para ${only}`;
  return [
    some(sums.spent) && `pagou ${money(sums.spent)}`,
    some(sums.stored) && `guardou ${money(sums.stored)}`,
    some(sums.left) && `sobrou ${money(sums.left)}`,
  ]
    .filter(Boolean)
    .join(" · ");
}

function Head({
  name,
  note,
  total,
  waiting,
  done,
}: {
  name: string;
  note: string;
  total: string;
  waiting: number;
  done: boolean;
}) {
  return (
    <>
      <span className="min-w-0 flex-1">
        <span className="block font-medium break-words">{name}</span>
        <span className="text-muted block text-sm break-words">{note}</span>
      </span>
      <span className="shrink-0 pl-3 text-right">
        <span className="block font-semibold tabular-nums">{total}</span>
        {waiting > 0 ? (
          <span className="text-muted block text-xs">{waiting} a conferir</span>
        ) : (
          done && <span className="text-gain block text-xs font-medium">✓ conferido</span>
        )}
      </span>
    </>
  );
}

/** Entradas parecidas numa linha que se abre; sozinha no grupo, a entrada aparece direto. */
export function Group({ group, ...actions }: { group: IncomeGroup } & Actions) {
  if (group.cards.length === 1) return <Income card={group.cards[0]} {...actions} />;
  const checked = group.cards.filter((c) => c.done).length;
  return (
    <details>
      <summary className={SUMMARY}>
        <Head
          name={group.label}
          note={`${count(group.cards.length, "entrada")} · ${wentTo(group, actions.money)}`}
          total={actions.money(group.total)}
          waiting={group.cards.reduce((sum, c) => sum + c.open.length, 0)}
          done={checked === group.cards.length}
        />
      </summary>
      <ul className="border-line divide-line mb-3 ml-1.5 divide-y border-l pl-4">
        {group.cards.map((card) => (
          <li key={card.key}>
            <Income card={card} {...actions} />
          </li>
        ))}
      </ul>
    </details>
  );
}

export function Income({ card, money, busy, onConfirm, onChoose }: { card: IncomeCard } & Actions) {
  const items = card.groups.flatMap((g) => g.items);
  const only = items.length === 1 && !some(card.left) ? items[0].name : undefined;
  return (
    <details>
      <summary className={SUMMARY}>
        <Head
          name={card.name}
          note={[card.date && formatDate(card.date).slice(0, 5), wentTo(card, money, only)]
            .filter(Boolean)
            .join(" · ")}
          total={money(card.total)}
          waiting={card.open.length}
          done={card.done}
        />
      </summary>
      <div className="flex flex-col gap-2 pb-4 pl-5">
        {card.kind === "had" && (
          <p className="text-muted text-sm">
            As entradas do mês não cobriram estes gastos. Se um deles saiu de uma renda, abra a
            renda e escolha-o.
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
              <button
                type="button"
                disabled={busy}
                onClick={() => onConfirm(card)}
                className={ROW_ACTION}
              >
                Está certo
                <span className="sr-only">
                  : conferir {count(card.open.length, "lançamento")} de {card.name}
                </span>
              </button>
            )}
            <button
              type="button"
              disabled={busy}
              onClick={() => onChoose(card)}
              className={ROW_ACTION}
            >
              Escolher gastos<span className="sr-only"> de {card.name}</span>
            </button>
          </div>
        )}
      </div>
    </details>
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
      <ul className="divide-line max-h-[45dvh] divide-y overflow-y-auto text-sm">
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
