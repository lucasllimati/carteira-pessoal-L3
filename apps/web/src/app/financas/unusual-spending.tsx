"use client";

import { useCallback, useState } from "react";

import { BTN_LINK, CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import type { FinanceCategory } from "@/lib/finance";
import { formatDate, formatMoney } from "@/lib/format";

/** Gastos fora do padrão do mês (ideia C5). É um extra do Resumo: se falhar, não aparece. */
export function UnusualSpending({
  month,
  categories,
  hidden,
}: {
  month: string;
  categories: FinanceCategory[];
  hidden: boolean;
}) {
  const load = useCallback(() => api.listUnusualSpending(month), [month]);
  const found = useResource(load);
  if (found.state.kind !== "ready") return null;
  return (
    <UnusualList
      items={found.state.data}
      categories={categories}
      hidden={hidden}
      onChecked={found.reload}
    />
  );
}

export function UnusualList({
  items,
  categories,
  hidden,
  onChecked,
}: {
  items: api.UnusualSpending[];
  categories: FinanceCategory[];
  hidden: boolean;
  onChecked: () => Promise<void>;
}) {
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  if (items.length === 0) return null;
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  const names = new Map(categories.map((c) => [c.id, c.name]));

  async function check(item: api.UnusualSpending) {
    setBusy(true);
    setMessage(null);
    try {
      await api.setTransactionMarks(item.id, item.tags, true);
      await onChecked();
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Não deu certo.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-labelledby="fin-unusual" className={CARD}>
      <div>
        <h2 id="fin-unusual" className={CARD_TITLE}>
          Gastos fora do padrão
        </h2>
        <p className={SUBTITLE}>Bem acima do que você costuma gastar na categoria.</p>
      </div>
      <ul className="divide-line divide-y text-sm">
        {items.map((item) => (
          <li
            key={item.id}
            className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 py-2.5"
          >
            <div className="min-w-0 flex-1 basis-56">
              <p className="font-medium break-words">
                {item.description}: {money(item.amount)}
              </p>
              <p className="text-muted">
                {formatDate(item.posted_on)} · {names.get(item.category_id) ?? "Categoria"} costuma
                ter gastos de {money(item.usual)}
              </p>
            </div>
            <button
              type="button"
              disabled={busy}
              onClick={() => void check(item)}
              className={BTN_LINK}
            >
              Está certo<span className="sr-only">: {item.description}</span>
            </button>
          </li>
        ))}
      </ul>
      <p role="alert" className="text-loss text-sm empty:hidden">
        {message ?? ""}
      </p>
      <p className="text-muted text-xs">
        &quot;Está certo&quot; marca o lançamento como conferido, e ele não aparece mais aqui.
      </p>
    </section>
  );
}
