"use client";

import { useCallback, useState } from "react";

import { LoadError } from "@/components/load-error";
import { BTN_PRIMARY, BTN_SECONDARY, NOTICE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { entryOf } from "@/lib/entry-name";
import { formatDate, formatMoney } from "@/lib/format";
import { linkBody, type LinkPlan } from "@/lib/link-marked";
import { count } from "@/lib/plural";
import { leftOf } from "@/lib/reconcile";

/** Liga os marcados de uma vez: quanto vai em cada um aparece antes do "Ligar". */
export function LinkMarked({
  plan,
  onDone,
}: {
  plan: LinkPlan;
  onDone: (text: string) => Promise<void>;
}) {
  const load = useCallback(() => api.getEntry(plan.anchor.id), [plan.anchor.id]);
  const { state, reload } = useResource(load);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function run(action: () => Promise<unknown>, text: string) {
    setBusy(true);
    setError(null);
    try {
      await action();
      await onDone(text);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu certo.");
      setBusy(false);
    }
  }

  if (state.kind === "loading")
    return (
      <div role="status" className="bg-mist h-32 animate-pulse rounded-xl">
        <span className="sr-only">Carregando o lançamento…</span>
      </div>
    );
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;

  const { anchor, others } = plan;
  const out = anchor.amount.startsWith("-");
  const found = linkBody(state.data, others);
  const money = (value: string) => formatMoney(value.replace("-", ""), anchor.currency);
  return (
    <div className="flex flex-col gap-4 text-sm">
      <p className={NOTICE}>
        {out ? "O gasto " : "A entrada "}
        <strong className="font-semibold">{entryOf(anchor).name}</strong>, de{" "}
        {formatDate(anchor.posted_on)}, tem {money(leftOf(anchor))} para ligar.
      </p>
      {plan.transfer && (
        <div className="border-line flex flex-col gap-3 rounded-xl border p-3">
          <p>
            É o mesmo valor em duas contas suas. Se foi só dinheiro mudando de conta, não é gasto
            nem renda.
          </p>
          <button
            type="button"
            disabled={busy}
            onClick={() =>
              void run(
                () =>
                  out
                    ? api.linkTransfer(anchor.id, others[0].id)
                    : api.linkTransfer(others[0].id, anchor.id),
                "Ligados como transferência.",
              )
            }
            className={`${BTN_SECONDARY} self-start`}
          >
            É transferência entre minhas contas
          </button>
        </div>
      )}
      {typeof found === "string" ? (
        <p className="text-warn-ink">{found}</p>
      ) : (
        <>
          <p>{out ? "Estas entradas devolvem o gasto:" : "Esta entrada paga:"}</p>
          <ul className="divide-line divide-y">
            {found.lines.map(({ other, amount }) => (
              <li key={other.id} className="flex items-baseline justify-between gap-4 py-2">
                <span className="min-w-0 break-words">
                  {entryOf(other).name}{" "}
                  <span className="text-muted">
                    · {formatDate(other.posted_on)} · {money(other.amount)}
                  </span>
                </span>
                <strong className="shrink-0 font-semibold tabular-nums">
                  {amount === "0.00" ? "não sobrou" : money(amount)}
                </strong>
              </li>
            ))}
          </ul>
          <button
            type="button"
            disabled={busy}
            onClick={() =>
              void run(
                () => api.updateEntry(anchor.id, found.body),
                `${count(found.lines.filter((l) => l.amount !== "0.00").length, "ligação feita", "ligações feitas")}.`,
              )
            }
            className={`${BTN_PRIMARY} self-start max-sm:w-full`}
          >
            {busy ? "Ligando…" : "Ligar"}
          </button>
          <p className="text-muted">Para mudar um valor ou desligar, abra o lançamento.</p>
        </>
      )}
      <p role="alert" className="text-loss empty:hidden">
        {error ?? ""}
      </p>
    </div>
  );
}
