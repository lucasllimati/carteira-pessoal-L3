"use client";

import { useCallback, useState } from "react";

import { usePortfolio } from "@/components/portfolio-provider";
import { BTN_SECONDARY, CARD, CARD_TITLE, FIELD, SUBTITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import type { BillPayment, FinanceAccount } from "@/lib/api";
import { entryOf } from "@/lib/entry-name";
import { formatDate, formatMoney } from "@/lib/format";
import { whenFree } from "@/lib/when-free";

/** Pagamento de fatura que está no gasto: some se não houver, e se a leitura falhar. */
export function BillPaymentsCard({
  month,
  accounts,
  onChanged,
}: {
  month: string;
  accounts: FinanceAccount[];
  onChanged: () => Promise<void>;
}) {
  const { hidden } = usePortfolio();
  const load = useCallback(() => whenFree(() => api.listBillPayments(month)), [month]);
  const { state, reload } = useResource(load);
  if (state.kind !== "ready" || state.data.length === 0) return null;
  return (
    <BillPaymentsList
      items={state.data}
      accounts={accounts}
      hidden={hidden}
      onMark={async (transaction, card) => {
        await api.markBillPayment(transaction, card);
        await Promise.all([reload(), onChanged()]);
      }}
    />
  );
}

export function BillPaymentsList({
  items,
  accounts,
  hidden,
  onMark,
}: {
  items: BillPayment[];
  accounts: Pick<FinanceAccount, "id" | "name">[];
  hidden: boolean;
  onMark: (transaction: string, card: string) => Promise<void>;
}) {
  return (
    <section aria-labelledby="fatura-em-dobro" className={CARD}>
      <div>
        <h2 id="fatura-em-dobro" className={CARD_TITLE}>
          Fatura contando duas vezes?
        </h2>
        <p className={SUBTITLE}>
          As compras do cartão já contam como gasto. Se este é o pagamento da fatura, ele não deve
          contar de novo.
        </p>
      </div>
      <ul className="divide-line divide-y">
        {items.map((item) => (
          <Row
            key={item.transaction.id}
            item={item}
            cards={accounts.filter((a) => item.card_ids.includes(a.id))}
            hidden={hidden}
            onMark={onMark}
          />
        ))}
      </ul>
    </section>
  );
}

function Row({
  item,
  cards,
  hidden,
  onMark,
}: {
  item: BillPayment;
  cards: Pick<FinanceAccount, "id" | "name">[];
  hidden: boolean;
  onMark: (transaction: string, card: string) => Promise<void>;
}) {
  const [card, setCard] = useState(item.card_id ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const entry = item.transaction;
  const { name } = entryOf(entry);

  async function mark() {
    if (!card) return setError("Escolha o cartão desta fatura.");
    setBusy(true);
    setError(null);
    try {
      await onMark(entry.id, card);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu para corrigir.");
      setBusy(false);
    }
  }

  return (
    <li className="flex flex-col gap-2 py-3 text-sm">
      <div className="flex items-baseline justify-between gap-3">
        <span className="min-w-0 font-medium break-words">{name}</span>
        <span className="shrink-0 font-semibold tabular-nums">
          {formatMoney(entry.amount.replace("-", ""), entry.currency, hidden)}
        </span>
      </div>
      <p className="text-muted">{formatDate(entry.posted_on)}</p>
      <div className="flex flex-wrap items-center gap-3">
        <select
          aria-label={`Cartão da fatura ${name}`}
          value={card}
          onChange={(event) => setCard(event.target.value)}
          className={`${FIELD} w-full sm:w-64`}
        >
          <option value="">Escolha o cartão</option>
          {cards.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>
        <button type="button" disabled={busy} onClick={() => void mark()} className={BTN_SECONDARY}>
          {busy ? "Corrigindo…" : "É a fatura deste cartão"}
          <span className="sr-only"> ({name})</span>
        </button>
      </div>
      {error && (
        <p role="alert" className="text-loss">
          {error}
        </p>
      )}
    </li>
  );
}
