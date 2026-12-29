"use client";

import Link from "next/link";
import { useCallback } from "react";

import { LoadError } from "@/components/load-error";
import { CARD, CARD_TITLE, KPI_1, SUBTITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { sumMoney, subtractMoney } from "@/lib/decimal";
import { currentMonth, shiftMonth } from "@/lib/finance";
import { formatDate, formatMoney, formatMonthLong } from "@/lib/format";
import { whenFree } from "@/lib/when-free";

type Owed = Pick<api.CardInvoice, "total" | "paid" | "status" | "due">;

/** O que falta pagar da fatura e em que pé ela está. */
export const leftToPay = (invoice: Owed) => subtractMoney(invoice.total, invoice.paid);
export function invoiceState({ status, due }: Owed): string {
  const day = formatDate(due);
  if (status === "paid") return "Já paga";
  if (status === "overdue") return `Venceu em ${day}`;
  return status === "open" ? `Ainda aberta, vence em ${day}` : `Fechada, vence em ${day}`;
}

/** Na janela da compra no cartão: a dívida é com o cartão, e quem recebe a renda é a fatura. */
export function CardDebt({
  card,
  month,
  money,
}: {
  card: api.FinanceAccount;
  month: string;
  money: (value: string) => string;
}) {
  const load = useCallback(
    () => whenFree(() => api.getCardInvoice(card.id, month)),
    [card.id, month],
  );
  const { state, reload } = useResource(load);
  return (
    <>
      <p className="text-sm">
        Compra no cartão é uma dívida: você paga na{" "}
        <strong className="font-semibold">
          fatura de {formatMonthLong(month)} do {card.name}
        </strong>
        , não com uma renda direto.
      </p>
      {state.kind === "loading" && (
        <p role="status" className="text-muted text-sm">
          Vendo a fatura…
        </p>
      )}
      {state.kind === "error" && <LoadError message={state.message} onRetry={reload} />}
      {state.kind === "ready" && (
        <p className="bg-mist rounded-xl p-3 text-sm">
          {invoiceState(state.data)}. Total {money(state.data.total)}
          {state.data.status !== "paid" && `, falta pagar ${money(leftToPay(state.data))}`}.
        </p>
      )}
      <p className="text-muted text-sm">
        Caiu na fatura errada? Troque em “Paga na fatura que vence em”. Para dizer que renda ou
        resgate paga a fatura inteira, abra{" "}
        <Link href="/financas?aba=cartoes" className="text-brand underline">
          Cartões e faturas
        </Link>
        .
      </p>
    </>
  );
}

type CardOwed = { card: api.FinanceAccount; invoice: api.CardInvoice };

/** Em "A receber e a pagar": as faturas que faltam pagar, deste mês e do próximo. */
export function CardDebts({
  accounts,
  hidden,
}: {
  accounts: api.FinanceAccount[];
  hidden: boolean;
}) {
  const load = useCallback(async (): Promise<CardOwed[]> => {
    const month = currentMonth();
    const cards = accounts.filter(
      (a) => a.kind === "credit_card" && !a.archived && a.currency === "BRL",
    );
    const found: CardOwed[] = [];
    // Um cartão por vez: cada fatura abre os lançamentos cifrados.
    for (const card of cards)
      for (const when of [month, shiftMonth(month, 1)])
        found.push({ card, invoice: await whenFree(() => api.getCardInvoice(card.id, when)) });
    return found;
  }, [accounts]);
  const { state, reload } = useResource(load);
  if (state.kind === "loading") return null;
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  return <CardDebtList items={state.data} hidden={hidden} />;
}

export function CardDebtList({ items, hidden }: { items: CardOwed[]; hidden: boolean }) {
  const owed = items
    .map((item) => ({ ...item, left: leftToPay(item.invoice) }))
    .filter((item) => item.invoice.status !== "paid" && !/^-|^0\.00$/.test(item.left))
    .sort((a, b) => a.invoice.due.localeCompare(b.invoice.due));
  if (owed.length === 0) return null;
  return (
    <section aria-labelledby="deve-aos-cartoes" className={CARD}>
      <div>
        <h2 id="deve-aos-cartoes" className={CARD_TITLE}>
          Você deve aos cartões
        </h2>
        <p className={`${KPI_1} mt-1`}>
          {formatMoney(sumMoney(owed.map((item) => item.left)), "BRL", hidden)}
        </p>
        <p className={SUBTITLE}>
          As faturas deste mês e do próximo que ainda faltam pagar. Este valor não entra na soma com
          as pessoas.
        </p>
      </div>
      <ul className="divide-line divide-y text-sm">
        {owed.map(({ card, invoice, left }) => (
          <li
            key={`${card.id}-${invoice.month}`}
            className="flex items-center justify-between gap-4 py-2.5"
          >
            <span className="min-w-0 break-words">
              <strong className="font-medium">{card.name}</strong>
              <span
                className={`block ${invoice.status === "overdue" ? "text-warn-ink font-medium" : "text-muted"}`}
              >
                {invoiceState(invoice)}
              </span>
            </span>
            <strong className="shrink-0 font-semibold tabular-nums">
              {formatMoney(left, "BRL", hidden)}
            </strong>
          </li>
        ))}
      </ul>
      <Link href="/financas?aba=cartoes" className="text-brand self-start text-sm underline">
        Ver as faturas
      </Link>
    </section>
  );
}
