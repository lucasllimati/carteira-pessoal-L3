"use client";

import { useState } from "react";

import { MoneyInput } from "@/components/number-input";
import { BTN_SECONDARY, CARD, FIELD, LABEL, ROW_QUIET, SUBTITLE } from "@/components/ui";
import * as api from "@/lib/api";
import { formatMoney } from "@/lib/format";
import { DECIMAL_HINT, parseDecimalInput } from "@/lib/forms";
import { checkText, HINT_TEXT } from "@/lib/invoice-check";

/** Conferir a fatura: a pessoa diz o total do banco e o app mostra se bate e onde olhar. */
export function InvoiceCheckCard({
  invoice,
  hidden,
  onChanged,
}: {
  invoice: api.CardInvoice;
  hidden: boolean;
  onChanged: () => Promise<void>;
}) {
  const { check, currency } = invoice;
  const [total, setTotal] = useState(hidden ? "" : (check?.bank_total.replace(".", ",") ?? ""));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const result = check && checkText(check, currency, hidden);

  async function save(value: string | null) {
    setBusy(true);
    setError("");
    try {
      await api.checkCardInvoice(invoice.card_id, invoice.month, value);
      await onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu certo.");
    } finally {
      setBusy(false);
    }
  }

  function submit(event: React.FormEvent) {
    event.preventDefault();
    const value = parseDecimalInput(total, 2);
    if (value === null) return setError(`Informe o total que o banco mostra (${DECIMAL_HINT}).`);
    void save(value);
  }

  return (
    <section aria-labelledby="conferir-fatura" className={CARD}>
      <div>
        <h2 id="conferir-fatura" className="font-display text-lg font-semibold">
          Conferir com o banco
        </h2>
        <p className={SUBTITLE}>
          Digite o total da fatura no app do banco. Nada é corrigido sozinho.
        </p>
      </div>
      <form onSubmit={submit} className="flex flex-wrap items-end gap-3">
        <label className={`${LABEL} w-44`}>
          Total no banco
          <MoneyInput
            value={total}
            onChange={(event) => setTotal(event.target.value)}
            className={FIELD}
          />
        </label>
        <button type="submit" disabled={busy} className={BTN_SECONDARY}>
          Conferir
        </button>
        {check && (
          <button
            type="button"
            disabled={busy}
            onClick={() => void save(null)}
            className={ROW_QUIET}
          >
            Apagar conferência
          </button>
        )}
      </form>
      <p role="alert" className="text-loss text-sm empty:hidden">
        {error}
      </p>
      {check && result && (
        <div className="flex flex-col gap-2">
          <p role="status" className={`font-medium ${result.ok ? "text-gain" : "text-warn-ink"}`}>
            {result.text}
          </p>
          {check.hints.length > 0 && (
            <ul className="divide-line divide-y text-sm">
              {check.hints.map((hint, index) => (
                <li
                  key={hint.transaction_id ?? `${hint.kind}-${index}`}
                  className="flex items-start justify-between gap-3 py-2.5"
                >
                  <span className="min-w-0 break-words">
                    <span className="block font-medium">{hint.description}</span>
                    <span className="text-muted">{HINT_TEXT[hint.kind]}</span>
                  </span>
                  <span className="shrink-0 tabular-nums">
                    {formatMoney(hint.amount.replace("-", ""), currency, hidden)}
                  </span>
                </li>
              ))}
            </ul>
          )}
          {!result.ok && check.hints.length === 0 && (
            <p className="text-muted text-sm">
              Nenhum lançamento sozinho tem esse valor. Veja se falta importar a fatura ou se há
              mais de uma diferença.
            </p>
          )}
        </div>
      )}
    </section>
  );
}
