"use client";

import { useId, useState } from "react";

import { LoadError } from "@/components/load-error";
import { BTN_PRIMARY, FIELD, LABEL, NOTICE, ROW_LINK } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { entryOf } from "@/lib/entry-name";
import { formatDate, formatMoney } from "@/lib/format";
import { reasonOf } from "@/lib/receivables";
import { comingInstallments, debtors, itemKey, payable, settlement } from "@/lib/settlement";

import { ReceivableForm } from "./receivable-form";

/** O dinheiro do acerto: uma entrada ou o que a pessoa já tinha adiantado. */
export type SettleSource = {
  body: { income_id: string } | { credit_id: string };
  title: string;
  amount: string;
  /** Já se sabe de quem é (o crédito). */
  who: string | null;
  /** Os itens que já vêm marcados. */
  marked?: string[];
};

type Keep = "" | "credit" | "income";

/** Um Pix paga vários: marcar o que ele cobre, ver a soma e ligar tudo de uma vez. */
export function SettlePanel(props: {
  source: SettleSource;
  onDone: (text: string) => Promise<void>;
}) {
  const { state, reload } = useResource(api.getReceivables);
  if (state.kind === "loading")
    return (
      <div role="status" className="bg-mist h-48 animate-pulse rounded-xl">
        <span className="sr-only">Carregando o que falta receber…</span>
      </div>
    );
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  return (
    <SettleForm
      {...props}
      open={payable(state.data.open)}
      onNew={async (body, origin) => {
        const { id } = await api.createReceivable(body, null, origin?.id ?? null);
        await reload();
        return id;
      }}
    />
  );
}

export function SettleForm({
  source,
  open,
  onNew,
  onDone,
}: {
  source: SettleSource;
  open: api.Receivable[];
  /** Lança o que a pessoa devia e ainda não estava aqui; devolve o id. */
  onNew: (body: api.ReceivableInput, origin: api.FinanceTransaction | null) => Promise<string>;
  onDone: (text: string) => Promise<void>;
}) {
  const key = useId();
  const people = debtors(open);
  const [who, setWho] = useState(
    () =>
      people.find((name) => name.toLowerCase() === source.who?.toLowerCase()) ??
      // Os já marcados podem ser de mais de uma pessoa: nenhum pode ficar escondido.
      (people.length === 1 && !source.marked ? people[0] : ""),
  );
  const [marked, setMarked] = useState<ReadonlySet<string>>(() => new Set(source.marked));
  const [whole, setWhole] = useState<ReadonlySet<string>>(new Set());
  const [keep, setKeep] = useState<Keep>("");
  const [adding, setAdding] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const money = (value: string) => formatMoney(value, "BRL");
  const shown = open.filter(
    (item) => who === "" || item.who === null || item.who.toLowerCase() === who.toLowerCase(),
  );
  const sums = settlement(shown, marked, whole, source.amount);
  const line = new Map(sums.lines.map((l) => [l.key, l]));
  const some = marked.size > 0 && sums.items.length > 0;
  const fromCredit = "credit_id" in source.body;
  // Do crédito, o que não for usado continua crédito: não há o que perguntar.
  const asks = some && sums.left !== "0.00" && !fromCredit;
  const owner = who || (shown.find((i) => marked.has(itemKey(i)) && i.who)?.who ?? "");

  const toggle = (set: ReadonlySet<string>, item: string, on: boolean) => {
    const next = new Set(set);
    if (on) next.add(item);
    else next.delete(item);
    return next;
  };

  async function save() {
    if (!some) return setError("Marque o que este dinheiro paga.");
    if (asks && keep === "") return setError("Diga o que é a sobra.");
    if (asks && keep === "credit" && !owner) return setError("Escolha de quem é o crédito.");
    setBusy(true);
    setError(null);
    try {
      await api.settle({
        ...source.body,
        items: sums.items,
        keep_for: asks && keep === "credit" ? owner : null,
      });
      await onDone(`${money(sums.used)} acertados${owner ? ` com ${owner}` : ""}.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu certo.");
      setBusy(false);
    }
  }

  async function create(body: api.ReceivableInput, origin: api.FinanceTransaction | null) {
    setBusy(true);
    setError(null);
    try {
      const id = await onNew(body, origin);
      setAdding(false);
      // O de todo mês não entra no acerto: não há o que marcar.
      if (body.monthly) return;
      const same = body.who.toLowerCase() === who.toLowerCase();
      if (!same) setWho("");
      setMarked(toggle(marked, id, true));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu certo.");
    } finally {
      setBusy(false);
    }
  }

  const missing = adding ? (
    <ReceivableForm
      current={null}
      fromExpense={false}
      start={{ who, amount: sums.left === "0.00" ? source.amount : sums.left }}
      busy={busy}
      onSave={(body, origin) => void create(body, origin)}
      onCancel={() => setAdding(false)}
    />
  ) : (
    <button
      type="button"
      onClick={() => setAdding(true)}
      className={`${ROW_LINK} -ml-3 self-start`}
    >
      + Lançar o que falta receber
    </button>
  );
  const problem = (
    <p role="alert" className="text-loss text-sm empty:hidden">
      {error ?? ""}
    </p>
  );

  if (open.length === 0)
    return (
      <div className="flex flex-col gap-4">
        <p className="text-muted text-sm">
          Ninguém te deve nada por aqui. Lance o que esta pessoa devia ou, em Lançamentos, use
          “Mudar vários” para dizer de quem são os gastos.
        </p>
        {missing}
        {problem}
      </div>
    );

  return (
    <div className="flex flex-col gap-4">
      <form
        noValidate
        className="flex flex-col gap-4"
        onSubmit={(event) => {
          event.preventDefault();
          void save();
        }}
      >
        <p className={NOTICE}>
          {source.title}: <strong className="font-semibold">{money(source.amount)}</strong>
        </p>
        {people.length > 1 && (
          <label className={LABEL}>
            De quem é este dinheiro?
            <select
              value={who}
              onChange={(e) => {
                setWho(e.target.value);
                setMarked(new Set());
                setWhole(new Set());
              }}
              className={FIELD}
            >
              <option value="">Todas as pessoas</option>
              {people.map((name) => (
                <option key={name} value={name}>
                  {name}
                </option>
              ))}
            </select>
          </label>
        )}
        <fieldset className="min-w-0">
          <legend className="text-sm font-medium">O que ele paga?</legend>
          <ul className="divide-line divide-y">
            {shown.map((item) => {
              const id = itemKey(item);
              const on = marked.has(id);
              const coming = comingInstallments(item);
              const parcel = item.expense?.installment;
              const now = line.get(id);
              const name = item.expense
                ? entryOf(item.expense).name
                : (reasonOf(item) ?? "Emprestado");
              return (
                <li key={id} className="flex flex-col gap-1 py-2 text-sm">
                  <label className="flex min-h-11 cursor-pointer items-center gap-3">
                    <input
                      type="checkbox"
                      checked={on}
                      onChange={(e) => setMarked(toggle(marked, id, e.target.checked))}
                      className="accent-brand size-5 shrink-0"
                    />
                    <span className="min-w-0 flex-1">
                      <span className="block font-medium break-words">
                        {name}
                        {parcel &&
                          !/\d\s*(\/|de)\s*\d+$/i.test(name) &&
                          `, parcela ${parcel.number} de ${parcel.total}`}
                      </span>
                      <span className="text-muted block">
                        {[formatDate(item.since), who === "" && (item.who ?? "Falta dizer quem")]
                          .filter(Boolean)
                          .join(" · ")}
                      </span>
                    </span>
                    <span className="shrink-0 font-semibold tabular-nums">
                      {money(item.amount)}
                    </span>
                  </label>
                  {on && coming && (
                    <div
                      role="radiogroup"
                      aria-label={`O que foi pago de ${name}`}
                      className="flex flex-wrap gap-x-5 pl-8"
                    >
                      {[false, true].map((all) => (
                        <label key={String(all)} className="flex min-h-11 items-center gap-2">
                          <input
                            type="radio"
                            name={`${key}-${id}`}
                            checked={whole.has(id) === all}
                            onChange={() => setWhole(toggle(whole, id, all))}
                            className="accent-brand size-4"
                          />
                          {all ? `A compra toda (mais ${money(coming)})` : "Só esta parcela"}
                        </label>
                      ))}
                    </div>
                  )}
                  {now && now.pays !== item.amount && (
                    <p className="text-warn-ink pl-8">
                      {now.pays === "0.00"
                        ? "O dinheiro acabou antes deste."
                        : `Paga ${money(now.pays)}; o resto continua a receber.`}
                    </p>
                  )}
                </li>
              );
            })}
          </ul>
        </fieldset>
        <dl aria-live="polite" className="bg-mist grid grid-cols-2 gap-3 rounded-xl p-3 text-sm">
          <div>
            <dt className="text-muted">Marcado</dt>
            <dd className="text-lg font-semibold tabular-nums">{money(sums.wanted)}</dd>
          </div>
          <div>
            <dt className="text-muted">{sums.missing === "0.00" ? "Sobram" : "Faltam"}</dt>
            <dd className="text-lg font-semibold tabular-nums">
              {money(sums.missing === "0.00" ? sums.left : sums.missing)}
            </dd>
          </div>
        </dl>
        {asks && (
          <fieldset className="text-sm">
            <legend className="font-medium">O que é a sobra de {money(sums.left)}?</legend>
            {(
              [
                [
                  "credit",
                  owner ? `Crédito de ${owner}: paga o próximo gasto` : "Crédito da pessoa",
                ],
                ["income", "Dinheiro meu: conta como renda"],
              ] as const
            ).map(([value, label]) => (
              <label key={value} className="flex min-h-11 items-center gap-2">
                <input
                  type="radio"
                  name={`${key}-sobra`}
                  checked={keep === value}
                  onChange={() => {
                    setKeep(value);
                    setError(null);
                  }}
                  className="accent-brand size-4"
                />
                {label}
              </label>
            ))}
          </fieldset>
        )}
        {problem}
        <button
          type="submit"
          disabled={busy || adding}
          className={`${BTN_PRIMARY} self-start max-sm:w-full`}
        >
          {busy ? "Ligando…" : "Ligar tudo"}
        </button>
      </form>
      {missing}
    </div>
  );
}
