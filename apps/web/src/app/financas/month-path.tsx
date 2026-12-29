"use client";

import { useCallback, useState } from "react";

import { LoadError } from "@/components/load-error";
import { Modal } from "@/components/modal";
import { BTN_PRIMARY, CARD, ROW_LINK } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { sumMoney } from "@/lib/decimal";
import type { FinanceCategory } from "@/lib/finance";
import { moveInOrder, sourceUses } from "@/lib/funding";
import { hasPath, withRefunds } from "@/lib/money-path";
import { whenFree } from "@/lib/when-free";

import type { OpenEntries } from "./finance-view";
import { MoneyPathCard } from "./money-path-card";
import { SourceList } from "./source-list";

/** O caminho do dinheiro: o desenho, o que cada entrada pagou e a ordem das rendas. */
export function MonthPath({
  month,
  categories,
  hidden,
  onEntries,
}: {
  month: string;
  categories: FinanceCategory[];
  hidden: boolean;
  onEntries: OpenEntries;
}) {
  const load = useCallback(async () => {
    const [funding, subcategories] = await Promise.all([
      whenFree(() => api.getFunding(month)),
      // Sem os nomes, o caminho ainda abre: vai da categoria aos lançamentos.
      api.listSubcategories().catch(() => []),
    ]);
    return { ...funding, subcategories: new Map(subcategories.map((s) => [s.id, s.name])) };
  }, [month]);
  const { state, reload } = useResource(load);
  const [ordering, setOrdering] = useState(false);
  if (state.kind === "loading")
    return (
      <div role="status" className="bg-surface h-72 animate-pulse rounded-2xl">
        <span className="sr-only">Montando o caminho do dinheiro…</span>
      </div>
    );
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  const names = new Map(categories.map((c) => [c.id, c.name]));
  const flows = withRefunds(state.data);
  const back = sumMoney(state.data.returned.map((item) => item.amount));
  if (!hasPath(flows))
    return (
      <p className={`${CARD} text-muted text-sm`}>
        O caminho aparece quando o mês tem uma entrada e um gasto.
      </p>
    );
  const used = new Set(state.data.flows.map((f) => f.source_category_id));
  const shown = state.data.order.filter((id) => used.has(id));
  return (
    <MoneyPathCard
      data={{ ...state.data, flows, categories: names }}
      refunds={state.data.returned.length > 0 ? back : null}
      hidden={hidden}
      onEntries={onEntries}
    >
      <SourceList
        uses={sourceUses({ ...state.data, flows })}
        hidden={hidden}
        onOrder={shown.length > 1 ? () => setOrdering(true) : undefined}
      />
      <Modal open={ordering} onClose={() => setOrdering(false)} title="Que renda paga primeiro?">
        {ordering && (
          <OrderForm
            order={state.data.order}
            shown={shown}
            names={names}
            onDone={async () => {
              await reload();
              setOrdering(false);
            }}
          />
        )}
      </Modal>
    </MoneyPathCard>
  );
}

export function OrderForm({
  order,
  shown,
  names,
  onDone,
}: {
  order: string[];
  /** Só as rendas deste mês: as outras guardam o lugar. */
  shown: string[];
  names: ReadonlyMap<string, string>;
  onDone: () => Promise<void>;
}) {
  const [next, setNext] = useState(order);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const rows = next.filter((id) => shown.includes(id));
  async function save(ids: string[]) {
    setBusy(true);
    setError(null);
    try {
      await api.setPayOrder(ids);
      await onDone();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu certo.");
      setBusy(false);
    }
  }
  return (
    <div className="flex flex-col gap-4">
      <p className="text-muted text-sm">
        Os resgates do mês pagam antes de todas. Depois, os gastos saem da primeira até ela acabar,
        depois da segunda, e assim por diante. Vale para todos os meses e não muda nenhum total.
      </p>
      <ol className="divide-line divide-y">
        {rows.map((id, index) => {
          const name = names.get(id) ?? "Categoria apagada";
          return (
            <li key={id} className="flex items-center gap-2 py-2 text-sm">
              <span className="min-w-0 flex-1 font-medium break-words">
                {index + 1}. {name}
              </span>
              <button
                type="button"
                disabled={index === 0}
                onClick={() => setNext(moveInOrder(next, rows, id, -1))}
                className={ROW_LINK}
              >
                Subir<span className="sr-only"> {name}</span>
              </button>
              <button
                type="button"
                disabled={index === rows.length - 1}
                onClick={() => setNext(moveInOrder(next, rows, id, 1))}
                className={ROW_LINK}
              >
                Descer<span className="sr-only"> {name}</span>
              </button>
            </li>
          );
        })}
      </ol>
      {error && (
        <p role="alert" className="text-loss text-sm">
          {error}
        </p>
      )}
      <button type="button" disabled={busy} onClick={() => void save(next)} className={BTN_PRIMARY}>
        Salvar a ordem
      </button>
      <button type="button" disabled={busy} onClick={() => void save([])} className={ROW_LINK}>
        Voltar à ordem do app
      </button>
    </div>
  );
}
