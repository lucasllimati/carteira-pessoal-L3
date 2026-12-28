"use client";

import { useId, useState } from "react";

import { LoadError } from "@/components/load-error";
import { PercentInput } from "@/components/number-input";
import {
  BTN_PRIMARY,
  BTN_SECONDARY,
  CARD,
  CARD_TITLE,
  FIELD,
  LABEL,
  NOTICE,
  ROW_ACTION,
  ROW_LINK,
  ROW_QUIET,
  SUBTITLE,
} from "@/components/ui";
import { useConfirm } from "@/components/confirm-dialog";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { parseDecimalInput, todayIso } from "@/lib/forms";
import { count } from "@/lib/plural";
import { ruleText } from "@/lib/split-rules";

/** Divisões de sempre: gastos de uma loja ou cartão que já chegam divididos com alguém. */
export function SplitRules({
  accounts,
  onSplit,
}: {
  accounts: api.FinanceAccount[];
  onSplit: () => Promise<void>;
}) {
  const { state, reload } = useResource(api.listSplitRules);
  const ask = useConfirm();
  const [editing, setEditing] = useState<string | null>(null);
  const [since, setSince] = useState(`${todayIso().slice(0, 7)}-01`);
  const [found, setFound] = useState<{ id: string; since: string; count: number } | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  if (state.kind === "loading") return null;
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  const rules = state.data;

  async function run(action: () => Promise<string>) {
    setBusy(true);
    setMessage(null);
    try {
      setMessage({ ok: true, text: await action() });
      return true;
    } catch (err) {
      setMessage({ ok: false, text: err instanceof Error ? err.message : "Não deu certo." });
      return false;
    } finally {
      setBusy(false);
    }
  }

  const save = async (rule: api.SplitRule | null, body: api.SplitRuleInput) => {
    const ok = await run(async () => {
      if (rule) await api.updateSplitRule(rule.id, body);
      else await api.createSplitRule(body);
      await reload();
      return "Pronto. Vale para o que for importado daqui em diante.";
    });
    if (ok) {
      setEditing(null);
      setFound(null);
    }
  };

  const remove = async (rule: api.SplitRule) => {
    const sure = await ask("O que ela já dividiu continua dividido.", {
      title: "Apagar esta divisão?",
      confirmLabel: "Apagar",
    });
    if (!sure) return;
    await run(async () => {
      await api.deleteSplitRule(rule.id);
      await reload();
      return "Divisão apagada.";
    });
  };

  const look = (rule: api.SplitRule) =>
    run(async () => {
      const result = await api.countSplitExisting(rule.id, since);
      setFound({ id: rule.id, since, count: result.count });
      return "";
    });

  const apply = (rule: api.SplitRule, day: string) =>
    run(async () => {
      const result = await api.splitExisting(rule.id, day);
      setFound(null);
      await onSplit();
      return `${count(result.count, "gasto dividido", "gastos divididos")} com ${rule.who}.`;
    });

  return (
    <section aria-labelledby="divisoes" className={CARD}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1 basis-64">
          <h2 id="divisoes" className={CARD_TITLE}>
            Divisões de sempre
          </h2>
          <p className={SUBTITLE}>
            Gastos de uma loja ou de um cartão que você sempre divide: quando chegam do banco ou de
            um arquivo, já entram divididos.
          </p>
        </div>
        {editing !== "new" && (
          <button type="button" onClick={() => setEditing("new")} className={BTN_SECONDARY}>
            Nova divisão
          </button>
        )}
      </div>
      <p
        role={message?.ok === false ? "alert" : "status"}
        className={`text-sm empty:hidden ${message?.ok === false ? "text-loss" : ""}`}
      >
        {message?.text ?? ""}
      </p>
      {editing === "new" && (
        <SplitForm
          accounts={accounts}
          current={null}
          busy={busy}
          onSave={(body) => void save(null, body)}
          onCancel={() => setEditing(null)}
        />
      )}
      {rules.length > 0 && (
        <ul className="divide-line divide-y text-sm">
          {rules.map((rule) => (
            <li key={rule.id} className="flex flex-col gap-3 py-3 first:pt-0 last:pb-0">
              {editing === rule.id ? (
                <SplitForm
                  accounts={accounts}
                  current={rule}
                  busy={busy}
                  onSave={(body) => void save(rule, body)}
                  onCancel={() => setEditing(null)}
                />
              ) : (
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <span className="min-w-0 flex-1 basis-56 break-words">
                    <strong className="font-medium">{rule.who}</strong>
                    <span className="text-muted"> · {ruleText(rule, accounts)}</span>
                  </span>
                  <span className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      disabled={busy || !since}
                      onClick={() => void look(rule)}
                      className={ROW_ACTION}
                    >
                      Usar nos que já estão aqui
                      <span className="sr-only">: {rule.who}</span>
                    </button>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => setEditing(rule.id)}
                      className={ROW_LINK}
                    >
                      Editar<span className="sr-only"> a divisão com {rule.who}</span>
                    </button>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void remove(rule)}
                      className={ROW_QUIET}
                    >
                      Apagar<span className="sr-only"> a divisão com {rule.who}</span>
                    </button>
                  </span>
                </div>
              )}
              {found?.id === rule.id && (
                <div className={`${NOTICE} flex flex-wrap items-end gap-3`}>
                  <label className={LABEL}>
                    Desde
                    <input
                      type="date"
                      value={since}
                      onChange={(event) => setSince(event.target.value)}
                      className={FIELD}
                    />
                  </label>
                  {since === found.since ? (
                    <>
                      <p className="min-w-0 flex-1 basis-48 self-center">
                        {found.count === 0
                          ? "Nenhum gasto para dividir desde esse dia."
                          : `${count(found.count, "gasto passa", "gastos passam")} a ser dividido com ${rule.who}.`}
                      </p>
                      {found.count > 0 && (
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => void apply(rule, found.since)}
                          className={BTN_PRIMARY}
                        >
                          Dividir
                        </button>
                      )}
                    </>
                  ) : (
                    <button
                      type="button"
                      disabled={busy || !since}
                      onClick={() => void look(rule)}
                      className={BTN_SECONDARY}
                    >
                      Contar de novo
                    </button>
                  )}
                  <button type="button" onClick={() => setFound(null)} className={ROW_QUIET}>
                    Fechar
                  </button>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function SplitForm({
  accounts,
  current,
  busy,
  onSave,
  onCancel,
}: {
  accounts: api.FinanceAccount[];
  current: api.SplitRule | null;
  busy: boolean;
  onSave: (body: api.SplitRuleInput) => void;
  onCancel: () => void;
}) {
  const key = useId();
  const [who, setWho] = useState(current?.who ?? "");
  const [store, setStore] = useState(current?.pattern ?? "");
  const [account, setAccount] = useState(current?.account_id ?? "");
  const [own, setOwn] = useState(current?.own_pct.replace(".", ",") ?? "50");
  const [error, setError] = useState("");
  const card = accounts.find((a) => a.id === account)?.kind === "credit_card";

  function submit(event: React.FormEvent) {
    event.preventDefault();
    const pct = parseDecimalInput(own, 2);
    if (!who.trim()) return setError("Diga com quem você divide.");
    if (!store.trim() && !card) return setError("Diga a loja ou escolha um cartão de crédito.");
    if (pct === null || pct.startsWith("-") || Number(pct) >= 100) {
      return setError("Sua parte: de 0% a menos de 100%.");
    }
    setError("");
    onSave({
      who: who.trim(),
      pattern: store.trim() || null,
      account_id: account || null,
      own_pct: pct,
    });
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-3">
      <div className="grid gap-3 sm:grid-cols-2">
        <label className={LABEL}>
          Com quem
          <input
            value={who}
            maxLength={60}
            autoComplete="off"
            onChange={(event) => setWho(event.target.value)}
            className={FIELD}
          />
        </label>
        <label className={LABEL}>
          Sua parte (%)
          <PercentInput
            value={own}
            aria-describedby={`${key}-parte`}
            onChange={(event) => setOwn(event.target.value)}
            className={FIELD}
          />
        </label>
        <label className={LABEL}>
          Loja (texto do extrato)
          <input
            value={store}
            maxLength={200}
            autoComplete="off"
            onChange={(event) => setStore(event.target.value)}
            className={FIELD}
          />
        </label>
        <label className={LABEL}>
          Conta ou cartão
          <select
            value={account}
            onChange={(event) => setAccount(event.target.value)}
            className={FIELD}
          >
            <option value="">Qualquer um</option>
            {accounts
              .filter((a) => (!a.archived && a.currency === "BRL") || a.id === account)
              .map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name}
                </option>
              ))}
          </select>
        </label>
      </div>
      <p id={`${key}-parte`} className="text-muted text-sm">
        0% quando o gasto é todo da outra pessoa. Sem loja, vale para tudo o que for comprado no
        cartão.
      </p>
      <p role="alert" className="text-loss text-sm empty:hidden">
        {error}
      </p>
      <div className="flex flex-wrap gap-2">
        <button type="submit" disabled={busy} className={BTN_PRIMARY}>
          Salvar
        </button>
        <button type="button" onClick={onCancel} className={BTN_SECONDARY}>
          Cancelar
        </button>
      </div>
    </form>
  );
}
