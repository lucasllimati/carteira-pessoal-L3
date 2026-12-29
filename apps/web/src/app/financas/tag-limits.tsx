"use client";

import { useCallback, useId, useState } from "react";

import { useConfirm } from "@/components/confirm-dialog";
import { LoadError } from "@/components/load-error";
import { MoneyInput } from "@/components/number-input";
import {
  BTN_LINK,
  BTN_PRIMARY,
  BTN_SECONDARY,
  CARD,
  CARD_TITLE,
  FIELD,
  LABEL,
  ROW_LINK,
  ROW_QUIET,
  SUBTITLE,
} from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { formatDate, formatMoney } from "@/lib/format";
import { DECIMAL_HINT, parseDecimalInput } from "@/lib/forms";

/** Quanto do teto já foi, de 0 a 100, para a barra. */
export function usedPct(limit: Pick<api.TagLimit, "amount" | "spent">): number {
  return Math.min(100, Math.round((Number(limit.spent) / Number(limit.amount)) * 100));
}

export function periodText(limit: Pick<api.TagLimit, "starts_on" | "ends_on">): string {
  const { starts_on: from, ends_on: to } = limit;
  if (from && to) return `de ${formatDate(from)} a ${formatDate(to)}`;
  if (from) return `desde ${formatDate(from)}`;
  if (to) return `até ${formatDate(to)}`;
  return "sem prazo";
}

/** Teto por etiqueta: quanto a pessoa quer gastar numa viagem ou numa obra. */
export function TagLimits({ version, hidden }: { version: number; hidden: boolean }) {
  // eslint-disable-next-line react-hooks/exhaustive-deps -- `version` só força a releitura
  const load = useCallback(() => api.listTagLimits(), [version]);
  const limits = useResource(load);
  const ask = useConfirm();
  const [editing, setEditing] = useState<api.TagLimit | "new" | null>(null);
  const [error, setError] = useState("");

  if (limits.state.kind === "loading") return null;
  if (limits.state.kind === "error") {
    return <LoadError message={limits.state.message} onRetry={limits.reload} />;
  }
  const items = limits.state.data;
  const remove = async (limit: api.TagLimit) => {
    const sure = await ask("Os lançamentos com a etiqueta continuam.", {
      title: `Tirar o teto de ${limit.tag}?`,
      confirmLabel: "Tirar",
    });
    if (!sure) return;
    try {
      setError("");
      await api.deleteTagLimit(limit.id);
      await limits.reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu certo.");
    }
  };
  return (
    <section aria-labelledby="tetos" className={CARD}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="tetos" className={CARD_TITLE}>
          Teto por etiqueta
        </h2>
        {editing === null && (
          <button type="button" onClick={() => setEditing("new")} className={BTN_LINK}>
            Novo teto
          </button>
        )}
      </div>
      {items.length === 0 && editing === null && (
        <p className={SUBTITLE}>
          Vai viajar ou fazer uma obra? Ponha a mesma etiqueta nos gastos e um teto aqui para ver
          quanto ainda sobra.
        </p>
      )}
      <p role="alert" className="text-loss text-sm empty:hidden">
        {error}
      </p>
      {editing !== null && (
        <LimitForm
          key={editing === "new" ? "new" : editing.id}
          limit={editing === "new" ? null : editing}
          onCancel={() => setEditing(null)}
          onSaved={async () => {
            setEditing(null);
            await limits.reload();
          }}
        />
      )}
      {items.length > 0 && (
        <LimitList items={items} hidden={hidden} onEdit={setEditing} onRemove={remove} />
      )}
    </section>
  );
}

export function LimitList({
  items,
  hidden,
  onEdit,
  onRemove,
}: {
  items: api.TagLimit[];
  hidden: boolean;
  onEdit: (limit: api.TagLimit) => void;
  onRemove: (limit: api.TagLimit) => Promise<void>;
}) {
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  return (
    <ul className="divide-line divide-y">
      {items.map((limit) => {
        const over = limit.left.startsWith("-");
        return (
          <li key={limit.id} className="flex flex-col gap-2 py-3 text-sm">
            <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
              <h3 className="font-semibold break-words">
                {limit.tag} <span className="text-muted font-normal">· {periodText(limit)}</span>
              </h3>
              <p className="tabular-nums">
                {money(limit.spent)} de {money(limit.amount)}
              </p>
            </div>
            {!hidden && (
              <div aria-hidden="true" className="bg-mist h-2 overflow-hidden rounded-full">
                <div
                  className={`h-full rounded-full ${over ? "bg-loss" : "bg-brand"}`}
                  style={{ width: `${usedPct(limit)}%` }}
                />
              </div>
            )}
            {limit.owed.length > 0 && (
              <p className="break-words">
                Ainda te devem:{" "}
                {limit.owed
                  .map((one) => `${one.who ?? "sem nome"} ${money(one.amount)}`)
                  .join(", ")}
                .
              </p>
            )}
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className={over ? "text-loss font-medium" : "text-muted"}>
                {over
                  ? `Passou ${money(limit.left.slice(1))} do teto`
                  : `Sobram ${money(limit.left)}`}
              </p>
              <div className="flex">
                <button type="button" onClick={() => onEdit(limit)} className={ROW_LINK}>
                  Editar<span className="sr-only"> o teto de {limit.tag}</span>
                </button>
                <button type="button" onClick={() => void onRemove(limit)} className={ROW_QUIET}>
                  Tirar<span className="sr-only"> o teto de {limit.tag}</span>
                </button>
              </div>
            </div>
          </li>
        );
      })}
    </ul>
  );
}

function LimitForm({
  limit,
  onSaved,
  onCancel,
}: {
  limit: api.TagLimit | null;
  onSaved: () => Promise<void>;
  onCancel: () => void;
}) {
  const id = useId();
  const [tag, setTag] = useState(limit?.tag ?? "");
  const [amount, setAmount] = useState(limit?.amount.replace(".", ",") ?? "");
  const [from, setFrom] = useState(limit?.starts_on ?? "");
  const [to, setTo] = useState(limit?.ends_on ?? "");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    const value = parseDecimalInput(amount, 2);
    if (!tag.trim()) return setError("Escreva a etiqueta.");
    if (value === null || Number(value) <= 0) return setError(`Informe o teto (${DECIMAL_HINT}).`);
    if (from && to && from > to) return setError("O fim não pode ser antes do começo.");
    setBusy(true);
    setError("");
    try {
      await api.saveTagLimit({
        tag: tag.trim(),
        amount: value,
        starts_on: from || null,
        ends_on: to || null,
      });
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
      className="bg-mist grid gap-4 rounded-xl p-4 sm:grid-cols-2"
    >
      <label className={LABEL}>
        Etiqueta
        <input
          value={tag}
          onChange={(event) => setTag(event.target.value)}
          readOnly={limit !== null}
          maxLength={24}
          placeholder="viagem"
          autoComplete="off"
          aria-describedby={`${id}-dica`}
          className={FIELD}
        />
      </label>
      <label className={LABEL}>
        Teto (R$)
        <MoneyInput
          value={amount}
          onChange={(event) => setAmount(event.target.value)}
          placeholder="3.000,00"
          className={FIELD}
        />
      </label>
      <label className={LABEL}>
        Começo (opcional)
        <input
          type="date"
          value={from}
          onChange={(event) => setFrom(event.target.value)}
          className={FIELD}
        />
      </label>
      <label className={LABEL}>
        Fim (opcional)
        <input
          type="date"
          value={to}
          onChange={(event) => setTo(event.target.value)}
          className={FIELD}
        />
      </label>
      <p id={`${id}-dica`} className="text-muted text-xs sm:col-span-2">
        Contam os gastos em reais com essa etiqueta no período; o que voltou (estorno) abate.
      </p>
      <p role="alert" className="text-loss text-sm empty:hidden sm:col-span-2">
        {error}
      </p>
      <div className="flex flex-wrap gap-3 sm:col-span-2">
        <button type="submit" disabled={busy} className={BTN_PRIMARY}>
          {busy ? "Salvando…" : "Salvar teto"}
        </button>
        <button type="button" onClick={onCancel} className={BTN_SECONDARY}>
          Cancelar
        </button>
      </div>
    </form>
  );
}
