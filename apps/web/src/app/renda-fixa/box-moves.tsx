"use client";

import { useState } from "react";

import { BTN_SECONDARY, FIELD } from "@/components/ui";
import type { BoxMove, BoxMoves } from "@/lib/api";
import { entryOf } from "@/lib/entry-name";
import { formatDate, formatMoney } from "@/lib/format";
import { count } from "@/lib/plural";

/** O que o extrato mostra de caixinha e ainda não entrou em nenhuma. */
export function BoxMovesList({
  found,
  hidden,
  onApply,
}: {
  found: BoxMoves;
  hidden: boolean;
  onApply: (transaction: string, box: string) => Promise<void>;
}) {
  if (found.moves.length === 0) return null;
  return (
    <details className="bg-mist rounded-2xl p-4" open={found.moves.length <= 3}>
      <summary className="focus-visible:outline-brand min-h-11 cursor-pointer content-center font-semibold focus-visible:outline-2">
        {count(found.moves.length, "movimento")} do extrato para pôr numa caixinha
      </summary>
      <p className="text-muted mt-1 text-sm">
        O extrato não diz qual é a caixinha. Escolha, e o saldo dela acompanha.
      </p>
      <ul className="divide-line divide-y">
        {found.moves.map((move) => (
          <Move
            key={move.transaction.id}
            move={move}
            boxes={found.boxes.filter((box) => move.box_ids.includes(box.id))}
            hidden={hidden}
            onApply={onApply}
          />
        ))}
      </ul>
    </details>
  );
}

function Move({
  move,
  boxes,
  hidden,
  onApply,
}: {
  move: BoxMove;
  boxes: BoxMoves["boxes"];
  hidden: boolean;
  onApply: (transaction: string, box: string) => Promise<void>;
}) {
  const [box, setBox] = useState(move.box_id ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const entry = move.transaction;
  const stored = entry.amount.startsWith("-");
  const what = `${stored ? "Guardou" : "Tirou"} ${formatMoney(entry.amount.replace("-", ""), "BRL", hidden)}`;

  async function apply() {
    if (!box) return setError("Escolha a caixinha.");
    setBusy(true);
    setError(null);
    try {
      await onApply(entry.id, box);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu para salvar.");
      setBusy(false);
    }
  }

  return (
    <li className="flex flex-col gap-2 py-3 text-sm">
      <p>
        <span className="font-semibold tabular-nums">{what}</span>
        <span className="text-muted break-words">
          {" "}
          · {formatDate(entry.posted_on)} · {entryOf(entry).name}
        </span>
      </p>
      <div className="flex flex-wrap items-center gap-3">
        <select
          aria-label={`Caixinha: ${what} em ${formatDate(entry.posted_on)}`}
          value={box}
          onChange={(event) => setBox(event.target.value)}
          className={`${FIELD} w-full sm:w-64`}
        >
          <option value="">Escolha a caixinha</option>
          {boxes.map((b) => (
            <option key={b.id} value={b.id}>
              {b.name}
            </option>
          ))}
        </select>
        <button
          type="button"
          disabled={busy}
          onClick={() => void apply()}
          className={BTN_SECONDARY}
        >
          {busy ? "Salvando…" : "Pôr nesta caixinha"}
          <span className="sr-only">
            {" "}
            ({what} em {formatDate(entry.posted_on)})
          </span>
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
