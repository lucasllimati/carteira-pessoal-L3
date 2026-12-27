"use client";

import { useState } from "react";

import { Skeleton } from "@/components/card";
import { useConfirm } from "@/components/confirm-dialog";
import { LoadError } from "@/components/load-error";
import { usePortfolio } from "@/components/portfolio-provider";
import { BTN_DANGER, BTN_SECONDARY, CARD, ROW_QUIET, SUBTITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { formatDate, formatMoney } from "@/lib/format";
import { trashDaysLeft, trashKind, trashName } from "@/lib/trash";

/** O que foi apagado nos últimos 30 dias, para pôr de volta. */
export function TrashView() {
  const { state, reload } = useResource(api.listTrash);
  const { hidden, refresh } = usePortfolio();
  const ask = useConfirm();
  const [now] = useState(() => new Date());
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  async function run(action: () => Promise<void>, done: string) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await action();
      setNotice(done);
      await Promise.all([reload(), refresh()]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu certo. Tente de novo.");
    } finally {
      setBusy(false);
    }
  }

  const empty = async () => {
    const sure = await ask("Tudo o que está aqui é apagado de vez.", {
      title: "Esvaziar a lixeira?",
      confirmLabel: "Esvaziar",
    });
    if (sure) await run(api.emptyTrash, "Lixeira vazia.");
  };
  const forget = async (item: api.TrashItem) => {
    const sure = await ask(`${trashName(item)} é apagado de vez.`, {
      title: "Apagar de vez?",
      confirmLabel: "Apagar",
    });
    if (sure) await run(() => api.forgetTrash(item.id), "Apagado de vez.");
  };

  return (
    <div className="flex flex-col gap-6">
      <h1 className="sr-only">Lixeira</h1>
      <p className={SUBTITLE}>
        Compras e vendas, proventos, investimentos e lançamentos de Finanças que você apagou ficam
        aqui por 30 dias. Comprovantes, transferências e outros vínculos não voltam junto.
      </p>
      <div className="contents">
        <p role="alert" className="text-loss text-sm empty:hidden">
          {error}
        </p>
        <p role="status" className="text-sm empty:hidden">
          {notice}
        </p>
      </div>
      {state.kind === "loading" && <Skeleton label="Abrindo a lixeira…" className="h-64" />}
      {state.kind === "error" && <LoadError message={state.message} onRetry={reload} />}
      {state.kind === "ready" && state.data.length === 0 && (
        <p className={`${CARD} text-muted text-sm`}>A lixeira está vazia.</p>
      )}
      {state.kind === "ready" && state.data.length > 0 && (
        <section aria-label="Itens apagados" className={CARD}>
          <ul className="divide-line divide-y">
            {state.data.map((item) => (
              <li
                key={item.id}
                className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 py-3 text-sm"
              >
                <div className="min-w-0 flex-1 basis-56">
                  <h2 className="font-semibold break-words">{trashName(item)}</h2>
                  <p className="text-muted tabular-nums">
                    {trashKind(item)}
                    {item.on_date && item.count === 1 && ` de ${formatDate(item.on_date)}`}
                    {item.amount &&
                      item.currency &&
                      item.count === 1 &&
                      ` · ${formatMoney(item.amount, item.currency, hidden)}`}
                  </p>
                  <p className="text-muted text-xs">
                    Apagado em {formatDate(item.deleted_at.slice(0, 10))} ·{" "}
                    {trashDaysLeft(item.until, now)}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() =>
                      void run(
                        () => api.restoreTrash(item.id),
                        `${trashName(item)} voltou para o lugar.`,
                      )
                    }
                    className={BTN_SECONDARY}
                  >
                    Pôr de volta
                    <span className="sr-only"> {trashName(item)}</span>
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void forget(item)}
                    className={ROW_QUIET}
                  >
                    Apagar
                    <span className="sr-only"> {trashName(item)} de vez</span>
                  </button>
                </div>
              </li>
            ))}
          </ul>
          <button
            type="button"
            disabled={busy}
            onClick={() => void empty()}
            className={`${BTN_DANGER} self-start`}
          >
            Esvaziar a lixeira
          </button>
        </section>
      )}
    </div>
  );
}
