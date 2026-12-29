"use client";

import { useState } from "react";

import { BTN_LINK, FIELD } from "@/components/ui";
import * as api from "@/lib/api";
import { entryOf } from "@/lib/entry-name";
import { formatDate, formatMoney } from "@/lib/format";
import { AUTO_WAY, WAY_CHOICES } from "@/lib/payment-ways";

import type { OpenEntries } from "./finance-view";

/** As formas que a pessoa pode dizer; "Automático" volta ao que o texto do banco conta. */
export function WayOptions() {
  return (
    <>
      <option value={AUTO_WAY}>Automático (texto do banco)</option>
      {WAY_CHOICES.map((choice) => (
        <option key={choice.value} value={choice.value}>
          {choice.label}
        </option>
      ))}
    </>
  );
}

/** Os lançamentos de uma forma numa conta, cada um com a sua forma para trocar. */
export function WayEntries({
  entries,
  account,
  month,
  hidden,
  onEntries,
  onChanged,
}: {
  entries: api.WayEntry[];
  account: string;
  month: string;
  hidden: boolean;
  onEntries: OpenEntries;
  onChanged: () => Promise<void>;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function choose(ids: string[], value: string) {
    setBusy(true);
    setError(null);
    try {
      await api.setPaidWith(ids, value === AUTO_WAY ? null : (value as api.PaidWith));
      await onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu certo.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="flex flex-col gap-2 pb-3">
      {entries.length > 1 && (
        <label className="flex flex-wrap items-center gap-2 text-sm font-medium">
          Todos estes foram
          <select
            value=""
            disabled={busy}
            onChange={(e) =>
              void choose(
                entries.map((entry) => entry.id),
                e.target.value,
              )
            }
            className={`${FIELD} sm:w-64`}
          >
            <option value="" disabled>
              Escolha
            </option>
            <WayOptions />
          </select>
        </label>
      )}
      {error && (
        <p role="alert" className="text-loss text-sm">
          {error}
        </p>
      )}
      <ul className="divide-line divide-y">
        {entries.map((entry) => {
          const { name } = entryOf(entry);
          return (
            <li key={entry.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2 text-sm">
              <span className="min-w-0 flex-1 basis-48">
                <button
                  type="button"
                  onClick={() => onEntries({ q: name, account, month })}
                  className={`${BTN_LINK} text-left break-words`}
                >
                  {name}
                </button>
                <span className="text-muted block">
                  {formatDate(entry.posted_on)} · {formatMoney(entry.amount, "BRL", hidden)}
                  {entry.learned && " · igual ao último que você marcou"}
                </span>
              </span>
              <select
                aria-label={`Forma de pagamento de ${name}`}
                value={entry.chosen ?? AUTO_WAY}
                disabled={busy}
                onChange={(e) => void choose([entry.id], e.target.value)}
                className={`${FIELD} sm:w-64`}
              >
                <WayOptions />
              </select>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
