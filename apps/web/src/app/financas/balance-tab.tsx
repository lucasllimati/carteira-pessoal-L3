"use client";

import { useCallback, useState } from "react";

import { useConfirm } from "@/components/confirm-dialog";
import { LoadError } from "@/components/load-error";
import { Segmented } from "@/components/segmented";
import {
  BTN_PRIMARY,
  BTN_SECONDARY,
  CARD,
  CARD_TITLE,
  NOTICE,
  ROW_LINK,
  SUBTITLE,
} from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { checkState, missingToClose } from "@/lib/closing";
import { currentMonth } from "@/lib/finance";
import { formatMoney, formatMonthLong } from "@/lib/format";
import { count } from "@/lib/plural";

import { BalanceChart } from "./balance-chart";
import { BalanceCheckCard } from "./balance-check-card";
import { CashAheadCard } from "./cash-ahead-card";
import type { TabName } from "./finance-view";
import type { Run } from "./resolve-panel";

/** Saldo: a conta dia a dia, a conferência com o banco e o fechamento do mês. */
export function BalanceTab(props: Props) {
  if (props.month > currentMonth())
    return (
      <p className={`${CARD} text-muted text-sm`}>
        Este mês ainda não começou. Para ver o que vem pela frente, abra a Previsão.
      </p>
    );
  return <Loaded {...props} />;
}

type Props = {
  month: string;
  hidden: boolean;
  onChanged: () => Promise<void>;
  onOpen: (tab: TabName) => void;
};

function Loaded({ month, hidden, onChanged, onOpen }: Props) {
  const load = useCallback(() => api.getClosing(month), [month]);
  const { state, reload } = useResource(load);
  const [chosen, setChosen] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (state.kind === "loading")
    return (
      <div role="status" className="bg-surface h-80 animate-pulse rounded-2xl">
        <span className="sr-only">Carregando o saldo…</span>
      </div>
    );
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  const data = state.data;
  const account = data.accounts.find((a) => a.account_id === chosen) ?? data.accounts[0];

  const run: Run = async (action) => {
    setBusy(true);
    setError(null);
    try {
      await action();
      await Promise.all([reload(), onChanged()]);
      return true;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu certo.");
      return false;
    } finally {
      setBusy(false);
    }
  };

  if (!account)
    return (
      <section className={`${CARD} items-start text-sm`}>
        <p className="text-muted">Nenhuma conta tinha saldo neste mês.</p>
        <button type="button" onClick={() => onOpen("accounts")} className={BTN_SECONDARY}>
          Ver as contas
        </button>
      </section>
    );
  return (
    <>
      {data.accounts.length > 1 && (
        <Segmented
          label="Conta"
          value={account.account_id}
          onChange={setChosen}
          options={data.accounts.map((a) => ({ value: a.account_id, label: a.name }))}
        />
      )}
      <p role="alert" className="text-loss text-sm empty:hidden">
        {error ?? ""}
      </p>
      <BalanceChart account={account} hidden={hidden} />
      <BalanceCheckCard
        key={account.account_id}
        account={account}
        month={month}
        asOf={data.as_of}
        closed={data.closed}
        hidden={hidden}
        busy={busy}
        run={run}
        onOpen={onOpen}
      />
      {month === currentMonth() && <CashAheadCard hidden={hidden} onOpen={onOpen} />}
      <CloseMonthCard
        data={data}
        hidden={hidden}
        busy={busy}
        run={run}
        onAccount={setChosen}
        onOpen={onOpen}
      />
    </>
  );
}

const STATE_TEXT = {
  matches: "✓ bate com o banco",
  stale: "conferir de novo",
  unchecked: "falta conferir",
  differs: "não bate",
} as const;

export function CloseMonthCard({
  data,
  hidden,
  busy,
  run,
  onAccount,
  onOpen,
}: {
  data: api.Closing;
  hidden: boolean;
  busy: boolean;
  run: Run;
  onAccount: (accountId: string) => void;
  onOpen: (tab: TabName) => void;
}) {
  const ask = useConfirm();
  const name = formatMonthLong(data.month);
  const missing = missingToClose(data);
  const broken = data.closed && !data.ready;
  return (
    <section aria-labelledby="fechar-mes" className={CARD}>
      <div>
        <h2 id="fechar-mes" className={CARD_TITLE}>
          {data.closed ? `${name} está fechado` : `Fechar ${name}`}
        </h2>
        <p className={SUBTITLE}>
          {data.closed
            ? "O que você lançar à mão não mexe mais no saldo deste mês. Nome, categoria e ligações continuam livres."
            : "Fechado, o mês fica protegido, e uma diferença nova só pode estar depois dele."}
        </p>
      </div>
      {broken && (
        <p className={`${NOTICE} text-loss`}>
          O saldo mudou depois de fechado, talvez por um extrato novo. Reabra o mês para conferir.
        </p>
      )}
      <ul className="divide-line divide-y text-sm">
        {data.accounts.map((account) => {
          const state = checkState(account, data.as_of);
          return (
            <li
              key={account.account_id}
              className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 py-2"
            >
              <span className="min-w-0 break-words">
                <span className="font-medium">{account.name}</span>{" "}
                <span className="text-muted tabular-nums">
                  {formatMoney(account.balance, account.currency, hidden)}
                </span>
              </span>
              {state === "matches" || data.accounts.length === 1 ? (
                <span className={state === "matches" ? "text-gain" : "text-muted"}>
                  {STATE_TEXT[state]}
                </span>
              ) : (
                <button
                  type="button"
                  onClick={() => {
                    onAccount(account.account_id);
                    window.scrollTo({ top: 0 });
                  }}
                  className={ROW_LINK}
                >
                  {STATE_TEXT[state]}
                  <span className="sr-only">: abrir {account.name}</span>
                </button>
              )}
            </li>
          );
        })}
        {data.pending > 0 && (
          <li className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 py-2">
            <span>
              {count(data.pending, "lançamento", "lançamentos")} para resolver
              <span className="text-muted"> (não impede fechar)</span>
            </span>
            <button type="button" onClick={() => onOpen("reconcile")} className={ROW_LINK}>
              Resolver
            </button>
          </li>
        )}
      </ul>
      {!data.closed &&
        missing.map((line) => (
          <p key={line} className="text-muted text-sm">
            {line}
          </p>
        ))}
      {data.closed ? (
        <button
          type="button"
          disabled={busy}
          onClick={() => void run(() => api.closeMonth(data.month, false))}
          className={`${BTN_SECONDARY} self-start`}
        >
          Reabrir {name}
        </button>
      ) : (
        <button
          type="button"
          disabled={busy || missing.length > 0}
          onClick={async () => {
            const sure = await ask(`Fechar ${name}? Dá para reabrir quando quiser.`, {
              title: "Fechar o mês",
              confirmLabel: "Fechar o mês",
            });
            if (sure) await run(() => api.closeMonth(data.month, true));
          }}
          className={`${BTN_PRIMARY} self-start`}
        >
          Fechar {name}
        </button>
      )}
    </section>
  );
}
