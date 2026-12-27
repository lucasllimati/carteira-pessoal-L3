"use client";

import { useState } from "react";

import { MoneyInput } from "@/components/number-input";
import { LoadError } from "@/components/load-error";
import {
  BTN_LINK,
  BTN_PRIMARY,
  BTN_SECONDARY,
  CARD,
  CARD_TITLE,
  FIELD,
  KPI_2,
  LABEL,
  ROW_QUIET,
  SUBTITLE,
} from "@/components/ui";
import { useConfirm } from "@/components/confirm-dialog";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { formatDate, formatMoney } from "@/lib/format";
import { DECIMAL_HINT, parseDecimalInput, todayIso } from "@/lib/forms";

/** Saldo do FGTS, informado à mão, fora do patrimônio: só sai nos casos da lei. */
export function FgtsCard({ hidden }: { hidden: boolean }) {
  const { state, reload } = useResource(api.getFgts);
  if (state.kind === "loading") {
    return (
      <div role="status" className="bg-surface h-40 animate-pulse rounded-2xl">
        <span className="sr-only">Carregando o FGTS…</span>
      </div>
    );
  }
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  return <FgtsContent data={state.data} hidden={hidden} reload={reload} />;
}

export function FgtsContent({
  data,
  hidden,
  reload,
}: {
  data: api.Fgts;
  hidden: boolean;
  reload: () => Promise<void>;
}) {
  const ask = useConfirm();
  const [adding, setAdding] = useState(false);
  const [error, setError] = useState("");
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  const remove = async (item: api.FgtsBalance) => {
    const sure = await ask(
      `O saldo de ${formatDate(item.on_date)} em ${item.employer} sai daqui.`,
      {
        title: "Excluir este saldo?",
        confirmLabel: "Excluir",
      },
    );
    if (!sure) return;
    try {
      setError("");
      await api.deleteFgts(item.id);
      await reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu certo.");
    }
  };
  return (
    <section aria-labelledby="fgts" className={CARD}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="fgts" className={CARD_TITLE}>
          FGTS
        </h2>
        {!adding && (
          <button type="button" onClick={() => setAdding(true)} className={BTN_LINK}>
            Informar saldo
          </button>
        )}
      </div>
      {data.balances.length > 0 && (
        <p className={KPI_2}>
          {money(data.total)}
          <span className="text-muted block font-sans text-sm font-normal">
            fora do patrimônio líquido
          </span>
        </p>
      )}
      <p className={SUBTITLE}>
        É seu, mas só sai nos casos da lei: demissão sem justa causa, casa própria, aposentadoria e
        outros. Por isso não entra no patrimônio nem na reserva. Veja o saldo no aplicativo FGTS.
      </p>
      <p role="alert" className="text-loss text-sm empty:hidden">
        {error}
      </p>
      {adding && (
        <FgtsForm
          employers={[...new Set(data.balances.map((b) => b.employer))]}
          onCancel={() => setAdding(false)}
          onSaved={async () => {
            setAdding(false);
            await reload();
          }}
        />
      )}
      {data.balances.length > 0 && (
        <details>
          <summary className="text-brand focus-visible:outline-brand min-h-11 cursor-pointer content-center rounded-sm text-sm font-semibold focus-visible:outline-2 sm:min-h-8">
            Ver os saldos informados
          </summary>
          <ul className="divide-line divide-y text-sm">
            {data.balances.map((item) => (
              <li
                key={item.id}
                className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 py-2"
              >
                <span className="min-w-0 break-words">
                  {item.employer} <span className="text-muted">em {formatDate(item.on_date)}</span>
                </span>
                <span className="flex items-center gap-1 tabular-nums">
                  {money(item.balance)}
                  <button type="button" onClick={() => void remove(item)} className={ROW_QUIET}>
                    Excluir
                    <span className="sr-only">
                      {" "}
                      o saldo de {item.employer} em {formatDate(item.on_date)}
                    </span>
                  </button>
                </span>
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}

function FgtsForm({
  employers,
  onSaved,
  onCancel,
}: {
  employers: string[];
  onSaved: () => Promise<void>;
  onCancel: () => void;
}) {
  const [employer, setEmployer] = useState(employers[0] ?? "");
  const [day, setDay] = useState(todayIso());
  const [balance, setBalance] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    const value = parseDecimalInput(balance, 2);
    if (!employer.trim()) return setError("Escreva o nome do empregador.");
    if (value === null) return setError(`Informe o saldo (${DECIMAL_HINT}).`);
    if (!day) return setError("Informe a data do saldo.");
    setBusy(true);
    setError("");
    try {
      await api.saveFgts({ employer: employer.trim(), on_date: day, balance: value });
      await onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não foi possível salvar.");
      setBusy(false);
    }
  }

  return (
    <form
      onSubmit={(event) => void submit(event)}
      noValidate
      className="bg-mist grid gap-4 rounded-xl p-4 sm:grid-cols-3"
    >
      <label className={LABEL}>
        Empregador
        <input
          value={employer}
          onChange={(event) => setEmployer(event.target.value)}
          list="fgts-empregadores"
          maxLength={60}
          autoComplete="off"
          className={FIELD}
        />
        <datalist id="fgts-empregadores">
          {employers.map((name) => (
            <option key={name} value={name} />
          ))}
        </datalist>
      </label>
      <label className={LABEL}>
        Saldo (R$)
        <MoneyInput
          value={balance}
          onChange={(event) => setBalance(event.target.value)}
          className={FIELD}
        />
      </label>
      <label className={LABEL}>
        Data do saldo
        <input
          type="date"
          value={day}
          max={todayIso()}
          onChange={(event) => setDay(event.target.value)}
          className={FIELD}
        />
      </label>
      <p role="alert" className="text-loss text-sm empty:hidden sm:col-span-3">
        {error}
      </p>
      <div className="flex flex-wrap gap-3 sm:col-span-3">
        <button type="submit" disabled={busy} className={BTN_PRIMARY}>
          {busy ? "Salvando…" : "Salvar saldo"}
        </button>
        <button type="button" onClick={onCancel} className={BTN_SECONDARY}>
          Cancelar
        </button>
      </div>
    </form>
  );
}
