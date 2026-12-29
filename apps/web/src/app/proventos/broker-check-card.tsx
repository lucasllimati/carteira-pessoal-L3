"use client";

import { useCallback, useState } from "react";

import { SignedMoney } from "@/components/finance";
import {
  BTN_PRIMARY,
  CARD,
  CARD_TITLE,
  FIELD,
  KPI_LABEL,
  LABEL,
  ROW_ACTION,
  SUBTITLE,
} from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import {
  checkMonths,
  type CheckRow,
  checkRows,
  checkTotals,
  differenceOf,
  STATUS_LABEL,
  toRegister,
} from "@/lib/broker-check";
import { formatDate, formatMoney, formatMonthLong } from "@/lib/format";
import { count } from "@/lib/plural";
import { INCOME_KIND } from "@/lib/screen-tables";
import { whenFree } from "@/lib/when-free";

/** O extrato da corretora ao lado de Proventos. Sem conta de corretora, não aparece. */
export function BrokerCheckCard({
  hidden,
  onRegistered,
}: {
  hidden: boolean;
  onRegistered: () => Promise<void>;
}) {
  const load = useCallback(() => whenFree(api.getBrokerCredits), []);
  const { state, reload } = useResource(load);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  if (state.kind !== "ready") return null;
  if (state.data.credits.length === 0 && state.data.loose === 0) return null;

  async function run(action: () => Promise<string>) {
    setBusy(true);
    setMessage(null);
    try {
      const text = await action();
      await reload();
      setMessage({ ok: true, text });
    } catch (err) {
      setMessage({ ok: false, text: err instanceof Error ? err.message : "Não deu certo." });
    } finally {
      setBusy(false);
    }
  }
  return (
    <BrokerCheck
      data={state.data}
      hidden={hidden}
      busy={busy}
      message={message}
      onRegister={(ids) =>
        void run(async () => {
          const { done } = await api.registerBrokerCredits(ids);
          await onRegistered();
          return `${count(done, "provento lançado", "proventos lançados")} com o valor que caiu.`;
        })
      }
      onArrange={() =>
        void run(async () => {
          const { done } = await api.arrangeBrokerEntries();
          return `${count(done, "lançamento organizado", "lançamentos organizados")} em Finanças.`;
        })
      }
    />
  );
}

export function BrokerCheck({
  data,
  hidden,
  busy,
  message = null,
  onRegister,
  onArrange,
}: {
  data: api.BrokerCredits;
  hidden: boolean;
  busy: boolean;
  message?: { ok: boolean; text: string } | null;
  onRegister: (ids: string[]) => void;
  onArrange: () => void;
}) {
  const all = checkRows(data);
  const months = checkMonths(all);
  const [chosen, setChosen] = useState("");
  const [onlyOpen, setOnlyOpen] = useState(false);
  const month = months.includes(chosen) ? chosen : "";
  const inMonth = month ? all.filter((row) => row.day.startsWith(month)) : all;
  const rows = onlyOpen ? inMonth.filter((row) => row.status !== "ok") : inMonth;
  const totals = checkTotals(inMonth);
  const open = inMonth.filter((row) => row.status !== "ok").length;
  const ready = toRegister(inMonth);
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  return (
    <section aria-labelledby="esperado-caiu" className={CARD}>
      <div>
        <h2 id="esperado-caiu" className={CARD_TITLE}>
          Esperado e o que caiu na corretora
        </h2>
        <p className={SUBTITLE}>
          Cada provento do extrato da corretora ao lado do que está aqui em Proventos
          {data.since && `, desde ${formatDate(data.since)}`}. O valor do extrato é o que você
          realmente ganhou. Só muda algo com o seu OK.
        </p>
      </div>
      <p
        role={message?.ok === false ? "alert" : "status"}
        className={`text-sm empty:hidden ${message?.ok === false ? "text-loss" : "text-gain"}`}
      >
        {message?.text ?? ""}
      </p>
      {data.loose > 0 && (
        <div className="bg-mist flex flex-wrap items-center justify-between gap-3 rounded-xl p-4 text-sm">
          <p className="min-w-0 flex-1 basis-64">
            {count(data.loose, "lançamento", "lançamentos")} da corretora sem categoria em Finanças.
            Provento vai para Rendimentos; compra, venda e dinheiro seu entrando ou saindo ficam
            fora dos gastos e das receitas.
          </p>
          <button type="button" disabled={busy} onClick={onArrange} className={ROW_ACTION}>
            Organizar
          </button>
        </div>
      )}
      {all.length > 0 && (
        <>
          <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <Figure label="Esperado em Proventos" value={money(totals.expected)} />
            <Figure label="Caiu na corretora" value={money(totals.fell)} />
            <Figure
              label="Diferença"
              value={<SignedMoney amount={totals.difference} currency="BRL" hidden={hidden} />}
            />
            <Figure label="Não bateram" value={`${open} de ${inMonth.length}`} />
          </dl>
          <div className="flex flex-wrap items-end justify-between gap-3">
            <label className={LABEL}>
              Mês
              <select
                className={FIELD}
                value={month}
                onChange={(event) => setChosen(event.target.value)}
              >
                <option value="">Todos</option>
                {months.map((item) => (
                  <option key={item} value={item}>
                    {formatMonthLong(item)}
                  </option>
                ))}
              </select>
            </label>
            <label className="flex items-center gap-2 py-2.5 text-sm">
              <input
                type="checkbox"
                checked={onlyOpen}
                onChange={(event) => setOnlyOpen(event.target.checked)}
                className="accent-brand size-4"
              />
              Só o que não bateu
            </label>
          </div>
          {ready.length > 0 && (
            <button
              type="button"
              disabled={busy}
              onClick={() => onRegister(ready)}
              className={`${BTN_PRIMARY} self-start`}
            >
              Lançar {count(ready.length, "provento", "proventos")} com o valor que caiu
            </button>
          )}
          {rows.length === 0 ? (
            <p className="text-muted text-sm">Tudo bateu com o extrato.</p>
          ) : (
            <Table rows={rows} money={money} hidden={hidden} busy={busy} onRegister={onRegister} />
          )}
          <p className="text-muted text-sm">
            “Não caiu” pode ser provento pago em outra corretora. “Valor diferente” não muda
            sozinho: confira e corrija no extrato de proventos, mais abaixo.
          </p>
        </>
      )}
    </section>
  );
}

function Figure({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div>
      <dt className={KPI_LABEL}>{label}</dt>
      <dd className="text-lg font-semibold tabular-nums">{value}</dd>
    </div>
  );
}

function Table({
  rows,
  money,
  hidden,
  busy,
  onRegister,
}: {
  rows: CheckRow[];
  money: (value: string) => string;
  hidden: boolean;
  busy: boolean;
  onRegister: (ids: string[]) => void;
}) {
  return (
    <div
      tabIndex={0}
      role="region"
      aria-label="Esperado e o que caiu, por provento"
      className="focus-visible:outline-brand relative max-h-[32rem] overflow-auto rounded-lg focus-visible:outline-2"
    >
      <table className="w-full text-sm tabular-nums sm:min-w-[40rem]">
        <thead className="text-muted text-xs">
          <tr>
            <th scope="col" className="py-2 text-left font-medium">
              Ativo
            </th>
            {["Esperado", "Caiu", "Diferença"].map((name) => (
              <th
                key={name}
                scope="col"
                className={`py-2 pl-3 text-right font-medium ${name === "Diferença" ? "hidden sm:table-cell" : ""}`}
              >
                {name}
              </th>
            ))}
            <th scope="col" className="hidden py-2 pl-4 text-left font-medium sm:table-cell">
              Situação
            </th>
          </tr>
        </thead>
        <tbody className="divide-line divide-y">
          {rows.map((row) => (
            <tr key={row.key} className={row.status === "ok" ? undefined : "bg-mist"}>
              <th scope="row" className="py-2 pl-2 text-left font-semibold">
                {row.ticker}
                <span className="text-muted block text-xs font-normal">
                  {formatDate(row.day)} ·{" "}
                  {row.reimbursement ? "Reembolso de ação alugada" : INCOME_KIND[row.kind]}
                </span>
                <span className="mt-1 block sm:hidden">
                  <Situation row={row} busy={busy} onRegister={onRegister} />
                </span>
              </th>
              <td className="py-2 pl-3 text-right">{row.expected ? money(row.expected) : "–"}</td>
              <td className="py-2 pl-3 text-right">{row.fell ? money(row.fell) : "–"}</td>
              <td className="hidden py-2 pl-3 text-right sm:table-cell">
                <SignedMoney amount={differenceOf(row)} currency="BRL" hidden={hidden} />
              </td>
              <td className="hidden py-2 pr-2 pl-4 sm:table-cell">
                <Situation row={row} busy={busy} onRegister={onRegister} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Situation({
  row,
  busy,
  onRegister,
}: {
  row: CheckRow;
  busy: boolean;
  onRegister: (ids: string[]) => void;
}) {
  const id = row.status === "missing" || row.status === "estimated" ? row.id : null;
  return (
    <>
      <span className={row.status === "ok" ? "text-muted font-normal" : "font-medium"}>
        {STATUS_LABEL[row.status]}
      </span>
      {id !== null && (
        <button
          type="button"
          disabled={busy}
          onClick={() => onRegister([id])}
          className={`${ROW_ACTION} ml-2`}
        >
          Lançar
          <span className="sr-only">
            {" "}
            {row.ticker}, {formatDate(row.day)}
          </span>
        </button>
      )}
    </>
  );
}
