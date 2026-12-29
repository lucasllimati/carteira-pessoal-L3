"use client";

import { useCallback } from "react";

import { BTN_SECONDARY, CARD, CARD_TITLE, ROW_ACTION, ROW_QUIET, SUBTITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { entryOf } from "@/lib/entry-name";
import { formatDate, formatMoney } from "@/lib/format";
import { whenFree } from "@/lib/when-free";

import type { Run } from "./run";

const ORIGIN: Record<string, string> = {
  manual: "digitado",
  bank: "do banco conectado",
  ofx: "do extrato",
  table: "da planilha",
};

/** "Para resolver": o mesmo lançamento que entrou por dois caminhos; some quando não há. */
export function RepeatedCard({
  month,
  hidden,
  busy,
  run,
}: {
  month: string;
  hidden: boolean;
  busy: boolean;
  run: Run;
}) {
  const load = useCallback(() => whenFree(() => api.listRepeated(month)), [month]);
  const { state, reload } = useResource(load);
  if (state.kind === "loading") return null;
  if (state.kind === "error") {
    return (
      <section aria-label="Lançamentos repetidos" className={CARD}>
        <p className="text-muted text-sm">Não deu para procurar lançamentos repetidos agora.</p>
        <button
          type="button"
          onClick={() => void reload()}
          className={`${BTN_SECONDARY} self-start`}
        >
          Tentar de novo
        </button>
      </section>
    );
  }
  const act = (action: (pair: api.RepeatedPair) => Promise<void>) => (pair: api.RepeatedPair) =>
    void run(async () => {
      await action(pair);
      await reload();
    });
  return (
    <RepeatedPairs
      pairs={state.data}
      hidden={hidden}
      busy={busy}
      onDrop={act(api.dropRepeated)}
      onKeep={act(api.keepRepeated)}
    />
  );
}

export function RepeatedPairs({
  pairs,
  hidden,
  busy,
  onDrop,
  onKeep,
}: {
  pairs: api.RepeatedPair[];
  hidden: boolean;
  busy: boolean;
  onDrop: (pair: api.RepeatedPair) => void;
  onKeep: (pair: api.RepeatedPair) => void;
}) {
  if (pairs.length === 0) return null;
  const line = (label: string, item: api.FinanceTransaction) => (
    <span className="block break-words">
      <span className="text-muted">{label}: </span>
      {entryOf(item).name}, {formatDate(item.posted_on)}, {ORIGIN[item.origin] ?? "importado"}
    </span>
  );
  return (
    <section aria-labelledby="repetidos" className={CARD}>
      <div>
        <h2 id="repetidos" className={CARD_TITLE}>
          Parecem repetidos
        </h2>
        <p className={SUBTITLE}>
          Mesma conta e mesmo valor, por caminhos diferentes. O que fica recebe a categoria, o nome
          e a observação que só o outro tinha.
        </p>
      </div>
      <ul className="divide-line divide-y text-sm">
        {pairs.map((pair) => (
          <li
            key={pair.drop.id}
            className="flex flex-wrap items-center justify-between gap-3 py-2.5"
          >
            <span className="min-w-0 flex-1 basis-56">
              <span className="block font-medium tabular-nums">
                {formatMoney(pair.keep.amount, pair.keep.currency, hidden)}
              </span>
              {line("Fica", pair.keep)}
              {line("Sai", pair.drop)}
            </span>
            <span className="flex flex-wrap">
              <button
                type="button"
                disabled={busy}
                onClick={() => onDrop(pair)}
                className={ROW_ACTION}
              >
                Apagar o repetido<span className="sr-only">: {entryOf(pair.drop).name}</span>
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => onKeep(pair)}
                className={ROW_QUIET}
              >
                São diferentes<span className="sr-only">: {entryOf(pair.drop).name}</span>
              </button>
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
