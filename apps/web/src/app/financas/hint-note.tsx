import { ROW_ACTION } from "@/components/ui";
import * as api from "@/lib/api";
import { entryOf } from "@/lib/entry-name";
import { formatDate, formatMoney } from "@/lib/format";
import type { Hint } from "@/lib/reconcile";

/** O "sim" de cada pergunta. */
export function acceptHint(item: api.FinanceTransaction, hint: Hint): Promise<unknown> {
  if (hint.kind === "refund") return api.linkReimbursement(hint.expense.id, item.id, null);
  if (hint.kind === "sum") return api.linkSeveralReimbursements(hint.expense.id, hint.ids);
  if (hint.kind === "category") return api.acceptGuesses([hint.guess]);
  return item.amount.startsWith("-")
    ? api.linkTransfer(item.id, hint.other.id)
    : api.linkTransfer(hint.other.id, item.id);
}

/**
 * O "sim" de vários. As categorias vão juntas; transferência e soma aparecem nos dois lados, e
 * cada uma só pode ser ligada uma vez.
 */
export async function acceptHints(
  found: { item: api.FinanceTransaction; hint: Hint }[],
): Promise<void> {
  const guesses = found.flatMap(({ hint }) => (hint.kind === "category" ? [hint.guess] : []));
  const done = new Set<string>();
  for (const { item, hint } of found) {
    if (hint.kind === "category") continue;
    const keys =
      hint.kind === "transfer" ? [item.id, hint.other.id] : hint.kind === "sum" ? hint.ids : [];
    if (keys.some((key) => done.has(key))) continue;
    await acceptHint(item, hint);
    keys.forEach((key) => done.add(key));
  }
  if (guesses.length > 0) await api.acceptGuesses(guesses);
}

/** O que o app acha que o lançamento é, para confirmar num toque. */
export function HintNote({
  item,
  hint,
  accountName,
  hidden,
  busy,
  onYes,
}: {
  item: api.FinanceTransaction;
  hint: Hint;
  accountName: (id: string) => string;
  hidden: boolean;
  busy: boolean;
  onYes: () => void;
}) {
  const money = (value: string) => formatMoney(value.replace("-", ""), item.currency, hidden);
  return (
    <div className="bg-mist flex flex-wrap items-center justify-between gap-2 rounded-xl px-3 py-2 text-sm">
      <p className="min-w-0 flex-1 basis-40 break-words">
        {hint.kind === "transfer" && (
          <>
            O mesmo valor {item.amount.startsWith("-") ? "entrou" : "saiu"} em{" "}
            <strong>{accountName(hint.other.account_id)}</strong> em{" "}
            {formatDate(hint.other.posted_on)}. É transferência entre suas contas?
          </>
        )}
        {hint.kind === "refund" && (
          <>
            É a devolução de <strong>{entryOf(hint.expense).name}</strong> (
            {formatDate(hint.expense.posted_on)}, {money(hint.expense.amount)})?
          </>
        )}
        {hint.kind === "sum" && (
          <>
            Com{" "}
            {hint.others.map((other, index) => (
              <span key={other.id}>
                {index > 0 && " e "}
                <strong>{entryOf(other).name}</strong> ({money(other.amount)})
              </span>
            ))}
            , fecha <strong>{entryOf(hint.expense).name}</strong> (
            {formatDate(hint.expense.posted_on)}, {money(hint.expense.amount)}). São a devolução
            dele?
          </>
        )}
        {hint.kind === "category" && (
          <>
            É <strong>{hint.guess.name}</strong>?
            {hint.guess.source === "history" && (
              <span className="text-muted"> Foi o que você escolheu antes.</span>
            )}
          </>
        )}
      </p>
      <button type="button" disabled={busy} onClick={onYes} className={`${ROW_ACTION} bg-surface`}>
        Sim<span className="sr-only"> ({entryOf(item).name})</span>
      </button>
    </div>
  );
}
