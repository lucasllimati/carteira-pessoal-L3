"use client";

import { useId, useState } from "react";

import { useConfirm } from "@/components/confirm-dialog";
import { MoneyInput } from "@/components/number-input";
import {
  BTN_PRIMARY,
  BTN_SECONDARY,
  CARD,
  CARD_TITLE,
  FIELD,
  KPI_3,
  KPI_LABEL,
  LABEL,
  NOTICE,
  ROW_ACTION,
  SUBTITLE,
} from "@/components/ui";
import * as api from "@/lib/api";
import { causeText, checkState, parseBalance } from "@/lib/closing";
import { entryOf } from "@/lib/entry-name";
import { formatDate, formatMoney, isNegative } from "@/lib/format";
import { DECIMAL_HINT } from "@/lib/forms";

import type { TabName } from "./finance-view";
import type { Run } from "./resolve-panel";

/** Quanto o banco mostra contra o app e, se não bate, onde pode estar a diferença. */
export function BalanceCheckCard({
  account,
  month,
  asOf,
  closed,
  hidden,
  busy,
  run,
  onOpen,
}: {
  account: api.AccountClosing;
  month: string;
  asOf: string;
  closed: boolean;
  hidden: boolean;
  busy: boolean;
  run: Run;
  onOpen: (tab: TabName) => void;
}) {
  const key = useId();
  const ask = useConfirm();
  const [text, setText] = useState("");
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const state = checkState(account, asOf);
  const money = (value: string) => formatMoney(value, account.currency, hidden);
  const save = async (balance: string) => {
    if (await run(() => api.checkBalance(account.account_id, month, balance))) {
      setText("");
      setEditing(false);
    }
  };
  const difference = account.difference ?? "0.00";
  const extra = !isNegative(difference);
  const size = difference.replace("-", "");
  const asking = !closed && (editing || state === "unchecked" || state === "stale");

  return (
    <section aria-labelledby={`${key}-titulo`} className={CARD}>
      <div>
        <h2 id={`${key}-titulo`} className={CARD_TITLE}>
          Bate com o banco?
        </h2>
        <p className={SUBTITLE}>
          {state === "matches"
            ? `Sim: conferido em ${formatDate(account.checked_on ?? asOf)}.`
            : state === "stale"
              ? `Batia em ${formatDate(account.checked_on ?? asOf)}. Confira de novo o saldo de ${formatDate(asOf)}.`
              : state === "differs"
                ? `Não em ${formatDate(account.checked_on ?? asOf)}. ${extra ? "O app tem dinheiro a mais: falta uma saída ou sobra uma entrada." : "O app tem dinheiro a menos: falta uma entrada ou sobra uma saída."}`
                : `Abra o app do banco e veja o saldo de ${formatDate(asOf)}.`}
        </p>
      </div>

      {state !== "unchecked" && (
        <dl className="grid grid-cols-2 gap-4 sm:grid-cols-3">
          <div>
            <dt className={KPI_LABEL}>No banco</dt>
            <dd className={KPI_3}>{money(account.bank_balance ?? "0.00")}</dd>
          </div>
          <div>
            <dt className={KPI_LABEL}>Diferença</dt>
            <dd className={`${KPI_3} ${state === "differs" ? "text-loss" : "text-gain"}`}>
              {state === "differs" ? `${money(size)} a ${extra ? "mais" : "menos"}` : "Nenhuma ✓"}
            </dd>
          </div>
        </dl>
      )}

      {asking && (
        <form
          className="flex flex-col gap-3"
          onSubmit={(event) => {
            event.preventDefault();
            const balance = parseBalance(text);
            setError(balance === null ? `Informe o saldo (${DECIMAL_HINT}).` : null);
            if (balance !== null) void save(balance);
          }}
        >
          {account.statement_balance !== null && (
            <div className={`${NOTICE} flex flex-wrap items-center justify-between gap-3`}>
              <p>
                O extrato importado diz{" "}
                <strong className="font-semibold">{money(account.statement_balance)}</strong>.
              </p>
              <button
                type="button"
                disabled={busy}
                onClick={() => void save(account.statement_balance ?? "0.00")}
                className={BTN_SECONDARY}
              >
                Usar este saldo
              </button>
            </div>
          )}
          <div className="flex flex-wrap items-end gap-3">
            <label className={`${LABEL} min-w-0 flex-1 basis-48 sm:max-w-60`}>
              Saldo no banco em {formatDate(asOf)}
              <MoneyInput
                allowNegative
                value={text}
                onChange={(e) => setText(e.target.value)}
                placeholder="0,00"
                aria-invalid={error !== null}
                aria-describedby={`${key}-erro`}
                className={FIELD}
              />
            </label>
            <button type="submit" disabled={busy} className={BTN_PRIMARY}>
              Conferir
            </button>
            {editing && (
              <button type="button" onClick={() => setEditing(false)} className={BTN_SECONDARY}>
                Cancelar
              </button>
            )}
          </div>
          <p id={`${key}-erro`} role="alert" className="text-loss text-sm empty:hidden">
            {error ?? ""}
          </p>
        </form>
      )}

      {state === "differs" && (
        <>
          <Causes account={account} hidden={hidden} busy={busy} run={run} onOpen={onOpen} />
          {!closed && (
            <div className="border-line flex flex-col gap-3 border-t pt-4 text-sm">
              <p className="text-muted max-w-prose">
                Não achou? O ajuste cria um lançamento de {money(size)} que acerta o saldo e não
                conta como renda nem gasto. Ele fica na lista e pode ser excluído.
              </p>
              <button
                type="button"
                disabled={busy}
                onClick={async () => {
                  const sure = await ask(
                    `Criar um ajuste de ${money(size)} em ${account.name}? Se faltar um lançamento de verdade, o melhor é lançá-lo.`,
                    { title: "Ajustar o saldo", confirmLabel: "Criar ajuste" },
                  );
                  if (sure) await run(() => api.adjustBalance(account.account_id, month));
                }}
                className={`${BTN_SECONDARY} self-start`}
              >
                Criar ajuste
              </button>
            </div>
          )}
        </>
      )}
      {!closed && !asking && (
        <button
          type="button"
          onClick={() => setEditing(true)}
          className={`${ROW_ACTION} self-start`}
        >
          Mudar o saldo do banco
        </button>
      )}
    </section>
  );
}

function Causes({
  account,
  hidden,
  busy,
  run,
  onOpen,
}: {
  account: api.AccountClosing;
  hidden: boolean;
  busy: boolean;
  run: Run;
  onOpen: (tab: TabName) => void;
}) {
  const ask = useConfirm();
  if (account.causes.length === 0)
    return (
      <p className={NOTICE}>
        O app não achou nada suspeito. Compare os lançamentos do mês com o extrato, um por um.
      </p>
    );
  const remove = async (entry: api.FinanceTransaction) => {
    const sure = await ask(
      `Excluir “${entryOf(entry).name}”, de ${formatDate(entry.posted_on)}? O saldo muda na hora.`,
      { title: "Excluir lançamento", confirmLabel: "Excluir" },
    );
    if (sure) await run(() => api.deleteFinanceTransaction(entry.id));
  };
  const flip = async (entry: api.FinanceTransaction) => {
    const out = entry.amount.startsWith("-");
    const sure = await ask(
      `Trocar “${entryOf(entry).name}” para ${out ? "entrada" : "saída"}? O saldo muda na hora.`,
      { title: "Trocar o tipo", confirmLabel: "Trocar" },
    );
    if (!sure) return;
    await run(async () => {
      await api.updateFinanceTransaction(entry.id, {
        account_id: entry.account_id,
        posted_on: entry.posted_on,
        amount: out ? entry.amount.slice(1) : `-${entry.amount}`,
        description: entry.description,
        note: entry.note,
        category_id: null,
      });
      // A categoria era do outro tipo: volta às regras.
      await api.categorizeFinanceTransaction(entry.id, { category_id: null });
    });
  };
  return (
    <div className="flex flex-col gap-2">
      <h3 className="font-semibold">Onde pode estar</h3>
      <ul className="divide-line divide-y text-sm">
        {account.causes.map((cause) => {
          const { title, hint } = causeText(cause);
          const typed = cause.entries.filter((entry) => entry.origin === "manual");
          return (
            <li
              key={`${cause.kind}-${cause.start ?? cause.entries.map((e) => e.id).join()}`}
              className="flex flex-col gap-2 py-3"
            >
              <p className="font-medium">
                {title}
                {cause.explains && (
                  <span className="bg-gain/10 text-gain ml-2 inline-block rounded-full px-2 py-0.5 text-xs">
                    explica a diferença toda
                  </span>
                )}
              </p>
              {cause.entries.length > 0 && (
                <ul className="bg-mist flex flex-col gap-1 rounded-xl p-3">
                  {cause.entries.map((entry) => (
                    <li key={entry.id} className="flex justify-between gap-4">
                      <span className="min-w-0 break-words">
                        {formatDate(entry.posted_on)}, {entryOf(entry).name}
                        <span className="text-muted">
                          {entry.origin === "manual" ? " (à mão)" : " (do extrato)"}
                        </span>
                      </span>
                      <span className="shrink-0 tabular-nums">
                        {formatMoney(entry.amount, account.currency, hidden)}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
              <p className="text-muted">
                {hint}
                {cause.kind === "opening" &&
                  ` Hoje: ${formatMoney(account.opening_balance, account.currency, hidden)} em ${formatDate(account.opening_date)}.`}
              </p>
              <div className="flex flex-wrap gap-2 empty:hidden">
                {(cause.kind === "duplicate" || cause.kind === "only_by_hand") &&
                  typed.length > 0 && (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void remove(typed[typed.length - 1])}
                      className={ROW_ACTION}
                    >
                      Excluir o lançado à mão
                    </button>
                  )}
                {cause.kind === "wrong_sign" && (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void flip(cause.entries[0])}
                    className={ROW_ACTION}
                  >
                    Trocar o tipo
                  </button>
                )}
                {(cause.kind === "gap" || cause.kind === "other_side") && (
                  <button type="button" onClick={() => onOpen("import")} className={ROW_ACTION}>
                    Importar extrato
                  </button>
                )}
                {cause.kind === "opening" && (
                  <button type="button" onClick={() => onOpen("accounts")} className={ROW_ACTION}>
                    Ver a conta
                  </button>
                )}
              </div>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
