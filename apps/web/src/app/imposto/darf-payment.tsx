"use client";

import { useId, useState } from "react";

import { Modal } from "@/components/modal";
import * as api from "@/lib/api";
import { formatDate, formatMoney, formatMonthLong } from "@/lib/format";
import { DECIMAL_HINT, parseDecimalInput, todayIso } from "@/lib/forms";

const PRIMARY =
  "bg-brand text-on-brand hover:bg-brand-strong focus-visible:outline-brand rounded-full px-4 py-2 text-sm font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 disabled:opacity-60";
const BUTTON =
  "border-line bg-surface hover:bg-mist focus-visible:outline-brand rounded-full border px-3.5 py-1.5 text-sm font-medium focus-visible:outline-2 focus-visible:outline-offset-2 disabled:opacity-60";
const INPUT =
  "border-line bg-bg focus-visible:outline-brand w-full rounded-xl border px-3 py-2 text-base focus-visible:outline-2 sm:text-sm";

const money = (value: string, hidden: boolean) => formatMoney(value, "BRL", hidden);
const toInput = (value: string) => value.replace(".", ",");

/** Botão "Marcar como pago": abre o diálogo com a data e os valores da guia. */
export function DarfPayButton({
  item,
  onChanged,
  label = "Marcar como pago",
}: {
  item: api.TaxMonth;
  onChanged: () => Promise<void>;
  label?: string;
}) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button
        type="button"
        className={BUTTON}
        aria-label={`${label}: DARF de ${formatMonthLong(item.month)}`}
        onClick={() => setOpen(true)}
      >
        {label}
      </button>
      <Modal open={open} onClose={() => setOpen(false)} title="Marcar o DARF como pago">
        {open && (
          <PayDarfForm
            item={item}
            onSaved={async () => {
              setOpen(false);
              await onChanged();
            }}
          />
        )}
      </Modal>
    </>
  );
}

/**
 * Formulário do pagamento: data (entre o início do mês de apuração e hoje) e o principal
 * (o DARF calculado como ponto de partida). Multa e juros só se pagou com atraso, como
 * estão na guia: o app não calcula atraso.
 */
function PayDarfForm({ item, onSaved }: { item: api.TaxMonth; onSaved: () => Promise<void> }) {
  const id = useId();
  const today = todayIso();
  const [paidOn, setPaidOn] = useState(today);
  const [principal, setPrincipal] = useState(toInput(item.darf));
  const [late, setLate] = useState(false);
  const [fine, setFine] = useState("");
  const [interest, setInterest] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    const principalValue = parseDecimalInput(principal, 2);
    const fineValue = late && fine.trim() ? parseDecimalInput(fine, 2) : "0";
    const interestValue = late && interest.trim() ? parseDecimalInput(interest, 2) : "0";
    if (!principalValue || fineValue === null || interestValue === null) {
      setError(`Confira os valores (${DECIMAL_HINT}).`);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api.payDarf(item.month, {
        paid_on: paidOn,
        principal: principalValue,
        fine: fineValue,
        interest: interestValue,
      });
      await onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não foi possível salvar.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={(event) => void submit(event)} className="flex flex-col gap-3 text-sm">
      <p className="text-muted">
        DARF de {formatMonthLong(item.month)}, código {item.darf_code}
        {item.due_date ? `, vence em ${formatDate(item.due_date)}` : ""}. Informe como está na guia
        paga.
      </p>
      <label htmlFor={`${id}-date`} className="font-medium">
        Data do pagamento
      </label>
      <input
        id={`${id}-date`}
        type="date"
        required
        value={paidOn}
        min={`${item.month}-01`}
        max={today}
        onChange={(event) => setPaidOn(event.target.value)}
        className={`${INPUT} sm:max-w-48`}
      />
      <label htmlFor={`${id}-principal`} className="font-medium">
        Valor principal pago (R$)
      </label>
      <input
        id={`${id}-principal`}
        inputMode="decimal"
        required
        value={principal}
        onChange={(event) => setPrincipal(event.target.value)}
        className={`${INPUT} sm:max-w-48`}
      />
      <label className="flex items-center gap-2">
        <input type="checkbox" checked={late} onChange={(event) => setLate(event.target.checked)} />
        Paguei com atraso (multa e juros da guia)
      </label>
      {late && (
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="flex flex-col gap-1 font-medium">
            Multa (R$)
            <input
              inputMode="decimal"
              value={fine}
              onChange={(event) => setFine(event.target.value)}
              className={INPUT}
            />
          </label>
          <label className="flex flex-col gap-1 font-medium">
            Juros (R$)
            <input
              inputMode="decimal"
              value={interest}
              onChange={(event) => setInterest(event.target.value)}
              className={INPUT}
            />
          </label>
        </div>
      )}
      {error && (
        <p role="alert" className="text-loss">
          {error}
        </p>
      )}
      <button type="submit" className={`${PRIMARY} self-start`} disabled={busy}>
        {busy ? "Salvando…" : "Marcar como pago"}
      </button>
    </form>
  );
}

/** O pagamento informado de um mês, com o aviso de pago a menor e o "Desfazer". */
export function DarfPaymentSummary({
  item,
  hidden,
  onChanged,
}: {
  item: api.TaxMonth;
  hidden: boolean;
  onChanged: () => Promise<void>;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const payment = item.payment;
  if (!payment) return null;
  const late = payment.fine !== "0.00" || payment.interest !== "0.00";

  async function undo() {
    setBusy(true);
    setError(null);
    try {
      await api.unpayDarf(item.month);
      await onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não foi possível desfazer.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="bg-mist flex flex-col gap-2 rounded-xl p-3">
      <p>
        <span className="text-gain font-semibold">Pago em {formatDate(payment.paid_on)}</span>:{" "}
        {money(payment.total, hidden)}
        {late && (
          <span className="text-muted">
            {" "}
            (principal {money(payment.principal, hidden)}, multa {money(payment.fine, hidden)},
            juros {money(payment.interest, hidden)})
          </span>
        )}
        .
      </p>
      {item.status === "paid_partial" && (
        <p className="text-warn-ink bg-warn-bg rounded-lg p-2">
          O principal pago é menor que o DARF calculado hoje ({money(item.darf, hidden)}). Os
          lançamentos podem ter mudado depois do pagamento: confira e, se faltar, pague a diferença.
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        <DarfPayButton item={item} onChanged={onChanged} label="Corrigir pagamento" />
        <button type="button" className={BUTTON} disabled={busy} onClick={() => void undo()}>
          {busy ? "Desfazendo…" : "Desfazer pagamento"}
        </button>
      </div>
      {error && (
        <p role="alert" className="text-loss">
          {error}
        </p>
      )}
    </div>
  );
}
