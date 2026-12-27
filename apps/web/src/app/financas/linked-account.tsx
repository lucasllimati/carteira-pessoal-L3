"use client";

import { useState } from "react";

import { BTN_PRIMARY, BTN_SECONDARY, FIELD, LABEL, ROW_LINK, ROW_QUIET } from "@/components/ui";
import { accountHint } from "@/lib/account-kinds";
import * as api from "@/lib/api";
import { problemText } from "@/lib/banks";
import { formatDate } from "@/lib/format";

import type { Run } from "./run";

const dateTime = new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeStyle: "short" });

/** Uma conta ligada ao banco: o que é, a última leitura, mudar o nome e desligar. */
export function LinkedAccount({
  link,
  account,
  busy,
  run,
  onUnlink,
  onChanged,
}: {
  link: api.BankLink;
  account: api.FinanceAccount | undefined;
  busy: boolean;
  run: Run;
  onUnlink: () => void;
  onChanged: () => Promise<void>;
}) {
  const [name, setName] = useState<string | null>(null);
  const [error, setError] = useState("");
  const shown = account?.name ?? "Conta";
  const problem = problemText(link.status);

  function close() {
    setName(null);
    setError("");
  }

  async function save(event: React.FormEvent) {
    event.preventDefault();
    const wanted = (name ?? "").trim();
    if (!wanted) return;
    setError("");
    // O erro fica ao lado do campo: com muitas contas, o do topo da página não aparece.
    await run(async () => {
      try {
        if (wanted !== shown) await api.renameFinanceAccount(link.account_id, wanted);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Não deu certo.");
        return;
      }
      setName(null);
      await onChanged();
    });
  }

  return (
    <li className="flex flex-wrap items-center justify-between gap-3 py-3">
      <div className="min-w-0 flex-1 basis-56">
        <h3 className="font-semibold break-words">{shown}</h3>
        <p className="text-sm">
          {account && `${accountHint(account)} · `}
          {link.bank}
        </p>
        <p className="text-muted text-sm">
          desde {formatDate(link.since)} · lido em {dateTime.format(new Date(link.synced_at))}
        </p>
        {problem && <p className="text-warn-ink text-sm font-medium">{problem}</p>}
      </div>
      {name === null ? (
        <div className="flex">
          <button type="button" disabled={busy} onClick={() => setName(shown)} className={ROW_LINK}>
            Mudar nome<span className="sr-only"> de {shown}</span>
          </button>
          <button type="button" disabled={busy} onClick={onUnlink} className={ROW_QUIET}>
            Desligar<span className="sr-only"> {shown}</span>
          </button>
        </div>
      ) : (
        <form
          onSubmit={(event) => void save(event)}
          onKeyDown={(event) => event.key === "Escape" && close()}
          className="flex w-full flex-wrap items-end gap-3"
        >
          <label className={`${LABEL} min-w-0 flex-1 basis-56`}>
            Novo nome de {shown}
            <input
              autoFocus
              required
              value={name}
              onChange={(event) => setName(event.target.value)}
              onFocus={(event) => event.currentTarget.select()}
              maxLength={60}
              autoComplete="off"
              placeholder="Ex.: Cartão do mercado"
              className={FIELD}
            />
          </label>
          <button type="submit" disabled={busy} className={BTN_PRIMARY}>
            Salvar
          </button>
          <button type="button" onClick={close} className={BTN_SECONDARY}>
            Cancelar
          </button>
          <p role="alert" className="text-loss w-full text-sm empty:hidden">
            {error}
          </p>
        </form>
      )}
    </li>
  );
}
