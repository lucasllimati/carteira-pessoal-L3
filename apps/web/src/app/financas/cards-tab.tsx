"use client";

import { useCallback, useState } from "react";

import { MoneyInput } from "@/components/number-input";
import { LoadError } from "@/components/load-error";
import { FIELD, LABEL, PRIMARY } from "@/components/trade-form";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { daysOf, mayShift, shiftOf } from "@/lib/card-invoice";
import { entryOf } from "@/lib/entry-name";
import { INVOICE_STATUS, invoiceRemaining, shiftMonth } from "@/lib/finance";
import { progressPercent } from "@/lib/decimal";
import { formatDate, formatMoney, formatMonthLong, formatShare } from "@/lib/format";
import { DECIMAL_HINT, parseDecimalInput, todayIso } from "@/lib/forms";
import { count, pick } from "@/lib/plural";
import { whenFree } from "@/lib/when-free";

import type { TabName } from "./finance-view";
import { CashOrInstallments } from "./cash-or-installments";
import { InvoiceCheckCard } from "./invoice-check";
import { InvoiceSource } from "./invoice-source";
import { RewardsCard } from "./rewards-card";
import { UpcomingInvoices } from "./upcoming-invoices";
import { CARD, ROW_LINK } from "@/components/ui";

/**
 * Cartões (Finanças F2): a fatura que vence no mês escolhido, com as compras, o pago,
 * a situação e as parcelas que ainda vêm; "Pagar fatura" lança a saída na conta e a
 * entrada no cartão, já como transferência (não é gasto: as compras já contaram).
 */
export function CardsTab({
  month,
  accounts,
  hidden,
  onChanged,
  onOpen,
}: {
  month: string;
  accounts: api.FinanceAccount[];
  hidden: boolean;
  onChanged: () => Promise<void>;
  onOpen: (tab: TabName) => void;
}) {
  const cards = accounts.filter((a) => a.kind === "credit_card" && !a.archived);
  const [cardId, setCardId] = useState(cards[0]?.id ?? "");
  const card = cards.find((c) => c.id === cardId) ?? cards[0];
  // Trocar uma compra de fatura muda também as próximas.
  const [moves, setMoves] = useState(0);

  if (!card) {
    return (
      <div className="flex flex-col gap-4">
        <section className={`${CARD} items-start`}>
          <h2 className="font-display text-lg font-semibold">Nenhum cartão ainda</h2>
          <p className="text-muted text-sm">
            Cadastre o cartão em Contas, com os dias de fechamento e vencimento. Depois importe a
            fatura (o arquivo OFX ou CSV que o banco oferece) ou lance as compras à mão.
          </p>
          <button type="button" onClick={() => onOpen("accounts")} className={PRIMARY}>
            Cadastrar cartão
          </button>
        </section>
        <RewardsCard hidden={hidden} />
        <CashOrInstallments />
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-4">
      {cards.length > 1 && (
        <label className={`${LABEL} max-w-xs`}>
          Cartão
          <select value={card.id} onChange={(e) => setCardId(e.target.value)} className={FIELD}>
            {cards.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </label>
      )}
      <Invoice
        key={`${card.id}-${month}`}
        card={card}
        month={month}
        accounts={accounts}
        hidden={hidden}
        onChanged={onChanged}
        onMoved={() => setMoves((n) => n + 1)}
        onOpen={onOpen}
      />
      <UpcomingInvoices
        key={`proximas-${card.id}-${month}-${moves}`}
        cardId={card.id}
        month={month}
        currency={card.currency}
        hidden={hidden}
      />
      <RewardsCard hidden={hidden} />
      <CashOrInstallments />
    </div>
  );
}

function Invoice({
  card,
  month,
  accounts,
  hidden,
  onChanged,
  onMoved,
  onOpen,
}: {
  card: api.FinanceAccount;
  month: string;
  accounts: api.FinanceAccount[];
  hidden: boolean;
  onChanged: () => Promise<void>;
  onMoved: () => void;
  onOpen: (tab: TabName) => void;
}) {
  const load = useCallback(
    () => whenFree(() => api.getCardInvoice(card.id, month)),
    [card.id, month],
  );
  const invoice = useResource(load);
  const [moving, setMoving] = useState(false);
  const [moved, setMoved] = useState<{ ok: boolean; text: string } | null>(null);
  const days = daysOf(card);

  async function move(item: api.FinanceTransaction, to: string | null, text: string) {
    setMoving(true);
    setMoved(null);
    try {
      await api.setTransactionInvoice(item.id, to);
      await invoice.reload();
      onMoved();
      setMoved({ ok: true, text });
    } catch (err) {
      setMoved({ ok: false, text: err instanceof Error ? err.message : "Não deu certo." });
    } finally {
      setMoving(false);
    }
  }
  /** Perto do fechamento, a compra pode ter caído na fatura vizinha. */
  function moveButton(item: api.FinanceTransaction) {
    if (days === null) return null;
    const { name } = entryOf(item);
    const back = shiftOf(item.posted_on, item.invoice, days) !== "0";
    const side = mayShift(item.posted_on, days);
    if (!back && side === null) return null;
    const to = shiftMonth(month, Number(side));
    return (
      <button
        type="button"
        disabled={moving}
        onClick={() =>
          void (back
            ? move(item, null, `${name} voltou para a fatura do fechamento.`)
            : move(item, to, `${name} foi para a fatura de ${formatMonthLong(to)}.`))
        }
        className={`${ROW_LINK} -ml-3`}
      >
        {back ? "Voltar à fatura do fechamento" : `Caiu na de ${formatMonthLong(to)}`}
        <span className="sr-only">: {name}</span>
      </button>
    );
  }

  if (invoice.state.kind === "loading") {
    return (
      <div role="status" className="bg-surface h-[85svh] animate-pulse rounded-2xl">
        <span className="sr-only">Carregando a fatura…</span>
      </div>
    );
  }
  if (invoice.state.kind === "error") {
    return <LoadError message={invoice.state.message} onRetry={invoice.reload} />;
  }
  const data = invoice.state.data;
  const remaining = invoiceRemaining(data.total, data.paid);
  const payers = accounts.filter(
    (a) => a.kind !== "credit_card" && !a.archived && a.currency === card.currency,
  );

  return (
    <div className="flex flex-col gap-4">
      <section
        aria-labelledby="card-invoice"
        className="bg-surface grid gap-4 rounded-2xl p-4 sm:grid-cols-4 sm:p-5"
      >
        <div className="sm:col-span-2">
          <h2 id="card-invoice" className="font-display text-lg font-semibold">
            Fatura de {card.name}
          </h2>
          <p className="text-muted text-sm">
            Fecha em {formatDate(data.closing)} e vence em {formatDate(data.due)} · compras de{" "}
            {formatDate(data.previous_closing)} até a véspera do fechamento
          </p>
        </div>
        <div>
          <p className="text-muted text-sm">Total</p>
          <p className="text-xl font-semibold tabular-nums">
            {formatMoney(data.total, data.currency, hidden)}
          </p>
        </div>
        <div>
          <p className="text-muted text-sm">Situação</p>
          <p className={`font-semibold ${data.status === "overdue" ? "text-loss" : ""}`}>
            {INVOICE_STATUS[data.status]}
          </p>
          <p className="text-muted text-xs tabular-nums">
            Pago {formatMoney(data.paid, data.currency, hidden)}
          </p>
        </div>
      </section>

      {data.limit && <CardLimit limit={data.limit} currency={data.currency} hidden={hidden} />}

      {data.currency === "BRL" && (
        <InvoiceSource
          key={`${card.id}-${month}`}
          cardId={card.id}
          month={month}
          money={(value) => formatMoney(value, "BRL", hidden)}
        />
      )}

      <InvoiceCheckCard
        key={`conferir-${data.check?.bank_total ?? ""}-${hidden}`}
        invoice={data}
        hidden={hidden}
        onChanged={invoice.reload}
      />

      {data.pending_transfers > 0 && (
        <p className="bg-mist rounded-2xl p-4 text-sm">
          {count(data.pending_transfers, "pagamento")} desta fatura no extrato da conta ainda{" "}
          {pick(data.pending_transfers, "não foi confirmado", "não foram confirmados")}. Até
          confirmar, {pick(data.pending_transfers, "ele aparece", "eles aparecem")} como devolução
          de compra e a fatura fica em aberto.{" "}
          <button
            type="button"
            onClick={() => onOpen("summary")}
            className="text-brand font-medium hover:underline"
          >
            Confirmar no Resumo
          </button>
        </p>
      )}

      {remaining !== "0.00" && (
        <PayForm
          key={`${remaining}-${hidden}`}
          card={card}
          payers={payers}
          remaining={remaining}
          hidden={hidden}
          onPaid={async () => {
            await Promise.all([invoice.reload(), onChanged()]);
          }}
        />
      )}

      <section aria-labelledby="card-entries" className="flex flex-col gap-2">
        <h2 id="card-entries" className="font-display text-lg font-semibold">
          Compras e estornos
        </h2>
        <p
          role={moved?.ok === false ? "alert" : "status"}
          className={`text-sm empty:hidden ${moved?.ok === false ? "text-loss" : "text-gain"}`}
        >
          {moved?.text ?? ""}
        </p>
        {data.entries.length === 0 ? (
          <p className="text-muted text-sm">Nenhuma compra nesta fatura.</p>
        ) : (
          <ul className="bg-surface divide-line divide-y rounded-2xl text-sm">
            {data.entries.map((item) => (
              <li key={item.id} className="flex items-center justify-between gap-3 px-4 py-3">
                <span className="min-w-0">
                  <span className="block truncate font-medium">{entryOf(item).name}</span>
                  <span className="text-muted block">{formatDate(item.posted_on)}</span>
                  {moveButton(item)}
                </span>
                {/* Mesmo sinal do extrato: compra sai (-), estorno entra (+, em verde). */}
                <span
                  className={`tabular-nums ${item.amount.startsWith("-") ? "" : "text-gain font-semibold"}`}
                >
                  {!hidden && (
                    <span aria-hidden="true">{item.amount.startsWith("-") ? "-" : "+"}</span>
                  )}
                  {formatMoney(item.amount.replace("-", ""), item.currency, hidden)}
                  <span className="sr-only">
                    {item.amount.startsWith("-") ? " (compra)" : " (estorno)"}
                  </span>
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>

      {data.projected.length > 0 && (
        <section aria-labelledby="card-projected" className="flex flex-col gap-2">
          <h2 id="card-projected" className="font-display text-lg font-semibold">
            Parcelas previstas nesta fatura
          </h2>
          <p className="text-muted text-sm">
            Das compras parceladas que já chegaram. Não somam no total até a parcela chegar.
          </p>
          <ul className="bg-mist divide-line divide-y rounded-2xl text-sm">
            {data.projected.map((item) => (
              <li
                key={`${item.posted_on}-${item.description}-${item.number}`}
                className="flex items-center justify-between gap-3 px-4 py-2.5"
              >
                <span className="min-w-0">
                  <span className="block truncate">{item.description}</span>
                  <span className="text-muted">
                    parcela {item.number} de {item.total} · prevista para{" "}
                    {formatDate(item.posted_on)}
                  </span>
                </span>
                <span className="tabular-nums">
                  {formatMoney(item.amount.replace("-", ""), data.currency, hidden)}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

const LIMIT_TEXT: Record<"ok" | "warn" | "over", string> = {
  ok: "Folgado",
  warn: "Perto do limite",
  over: "Passou do limite",
};
const LIMIT_BAR: Record<"ok" | "warn" | "over", string> = {
  ok: "var(--gain)",
  warn: "var(--warn-ink)",
  over: "var(--loss)",
};

/**
 * Limite do cartão hoje (não no mês da fatura): a dívida mais as parcelas que ainda vêm,
 * que o banco já reserva. Barra com a situação em palavras (aviso a partir de 80%);
 * oculto, sem valores, sem barra e sem situação.
 */
function CardLimit({
  limit,
  currency,
  hidden,
}: {
  limit: NonNullable<api.CardInvoice["limit"]>;
  currency: api.CardInvoice["currency"];
  hidden: boolean;
}) {
  const over = limit.available.startsWith("-");
  return (
    <section aria-labelledby="card-limit" className={CARD}>
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <h2 id="card-limit" className="font-display text-lg font-semibold">
          Limite
        </h2>
        <span className="text-sm tabular-nums">
          {formatMoney(limit.used, currency, hidden)} de{" "}
          {formatMoney(limit.limit, currency, hidden)}
        </span>
      </div>
      <div
        role="progressbar"
        aria-label="Quanto do limite está comprometido"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={hidden ? undefined : Math.min(Number(limit.pct_used), 100)}
        aria-valuetext={
          hidden ? "oculto" : `${formatShare(limit.pct_used)}, ${LIMIT_TEXT[limit.status]}`
        }
        className="bg-mist h-2 overflow-hidden rounded-full"
      >
        {!hidden && (
          <span
            className="block h-full rounded-full"
            style={{
              width: `${progressPercent(limit.used, limit.limit)}%`,
              background: LIMIT_BAR[limit.status],
            }}
          />
        )}
      </div>
      <p className="text-sm">
        {hidden ? (
          "Situação oculta"
        ) : (
          <>
            <span className={limit.status === "over" ? "text-loss font-medium" : ""}>
              {LIMIT_TEXT[limit.status]}
            </span>
            <span className="text-muted">
              {" "}
              · {over ? "passou" : "disponível"}{" "}
              {formatMoney(over ? limit.available.slice(1) : limit.available, currency, hidden)}
            </span>
          </>
        )}
      </p>
      <p className="text-muted text-xs">
        Conta o que você deve hoje mais as parcelas que ainda vão chegar, que o banco já reserva.
      </p>
    </section>
  );
}

function PayForm({
  card,
  payers,
  remaining,
  hidden,
  onPaid,
}: {
  card: api.FinanceAccount;
  payers: api.FinanceAccount[];
  remaining: string;
  hidden: boolean;
  onPaid: () => Promise<void>;
}) {
  const [values, setValues] = useState(() => ({
    from: payers.some((a) => a.id === card.payment_account_id)
      ? (card.payment_account_id ?? "")
      : (payers[0]?.id ?? ""),
    amount: hidden ? "" : remaining.replace(".", ","),
    day: todayIso(),
  }));
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  if (payers.length === 0) {
    return (
      <p className="text-muted text-sm">
        Para pagar por aqui, cadastre a conta que paga a fatura (mesma moeda).
      </p>
    );
  }

  async function pay(event: React.FormEvent) {
    event.preventDefault();
    const amount = parseDecimalInput(values.amount, 2);
    if (amount === null || /^0(\.0*)?$/.test(amount)) {
      setMessage({ ok: false, text: `Informe o valor pago (${DECIMAL_HINT}).` });
      return;
    }
    setBusy(true);
    setMessage(null);
    try {
      await api.payCardInvoice(card.id, {
        from_account_id: values.from,
        amount,
        posted_on: values.day,
      });
      setMessage({
        ok: true,
        text: "Fatura paga. O valor sai da conta, mas não conta como gasto: as compras do cartão já contaram.",
      });
      await onPaid();
    } catch (err) {
      setMessage({ ok: false, text: err instanceof Error ? err.message : "Não deu certo." });
    } finally {
      setBusy(false);
    }
  }

  return (
    <form
      onSubmit={(e) => void pay(e)}
      aria-label="Pagar fatura"
      className="bg-mist flex flex-wrap items-end gap-3 rounded-2xl p-4"
      noValidate
    >
      <label className={LABEL}>
        Pagar com
        <select
          value={values.from}
          onChange={(e) => setValues({ ...values, from: e.target.value })}
          className={FIELD}
        >
          {payers.map((a) => (
            <option key={a.id} value={a.id}>
              {a.name}
            </option>
          ))}
        </select>
      </label>
      <label className={LABEL}>
        Valor
        <MoneyInput
          value={values.amount}
          onChange={(e) => setValues({ ...values, amount: e.target.value })}
          className={`${FIELD} w-32`}
        />
      </label>
      <label className={LABEL}>
        Data
        <input
          type="date"
          value={values.day}
          onChange={(e) => setValues({ ...values, day: e.target.value })}
          className={FIELD}
        />
      </label>
      <button type="submit" disabled={busy} className={PRIMARY}>
        {busy ? "Lançando…" : "Pagar fatura"}
      </button>
      <p
        role="status"
        className={`basis-full text-sm empty:hidden ${message?.ok === false ? "text-loss" : "text-ink"}`}
      >
        {message?.text ?? ""}
      </p>
    </form>
  );
}
