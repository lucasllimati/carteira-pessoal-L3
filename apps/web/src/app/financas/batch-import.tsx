"use client";

import { useState } from "react";

import { PRIMARY, FIELD } from "@/components/trade-form";
import * as api from "@/lib/api";
import { batchFileSummary, latestMonth, recurringSkippedText } from "@/lib/finance";
import { formatDate, formatMoney, formatMonthLong } from "@/lib/format";
import { count, pick } from "@/lib/plural";

import { SkipRecurringOption } from "./skip-recurring";

const MAX_FILES = 20;
const MAX_BYTES = 2 * 1024 * 1024;

/**
 * Vários extratos de uma vez: uma chamada para a prévia do lote e uma para importar. A
 * conta de cada arquivo vem do número que está no OFX (ou a escolhida no topo) e pode ser
 * trocada arquivo a arquivo; as linhas ficam fechadas até a pessoa abrir. Um arquivo
 * recusado não impede os outros.
 */
export function BatchImport({
  files,
  defaultAccount,
  accounts,
  categories,
  hidden,
  onImported,
  onSeeEntries,
}: {
  files: File[];
  defaultAccount: string;
  accounts: api.FinanceAccount[];
  categories: Map<string, string>;
  hidden: boolean;
  onImported: () => Promise<void>;
  onSeeEntries: (month: string) => void;
}) {
  const [chosen, setChosen] = useState<string[]>(() => files.map(() => ""));
  const [items, setItems] = useState<api.BatchPreviewItem[] | null>(null);
  const [done, setDone] = useState<api.BatchImportedItem[] | null>(null);
  const [month, setMonth] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  // A linha que um recorrente já lançou fica de fora, a menos que a pessoa desmarque.
  const [skipRecurring, setSkipRecurring] = useState(true);
  const byId = new Map(accounts.map((a) => [a.id, a]));
  const tooBig = files.reduce((total, f) => total + f.size, 0) > MAX_BYTES;
  const limit =
    files.length > MAX_FILES
      ? `Escolha no máximo ${MAX_FILES} arquivos por vez.`
      : tooBig
        ? "Os arquivos juntos passam de 2 MB. Envie em partes."
        : null;

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setMessage(null);
    try {
      await action();
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Não deu certo.");
    } finally {
      setBusy(false);
    }
  }

  const look = (accountsPerFile: string[]) =>
    run(async () => {
      setItems(await api.previewBatch(defaultAccount, files, accountsPerFile));
    });

  const blocked = (item: api.BatchPreviewItem) =>
    item.preview === null ||
    item.preview.account_mismatch ||
    item.preview.currency_mismatch ||
    item.preview.kind_mismatch ||
    item.preview.already_imported;
  const ready = (items ?? [])
    .map((item, index) => ({ item, index }))
    .filter(
      ({ item }) => !blocked(item) && batchFileSummary(item.preview!.rows, skipRecurring).fresh > 0,
    );
  const total = ready.reduce(
    (n, { item }) => n + batchFileSummary(item.preview!.rows, skipRecurring).fresh,
    0,
  );
  const matched = (items ?? []).reduce(
    (n, item) =>
      n + (item.preview && !blocked(item) ? batchFileSummary(item.preview.rows).recurring : 0),
    0,
  );

  const confirm = () =>
    run(async () => {
      const result = await api.importBatch(
        defaultAccount,
        ready.map(({ index }) => files[index]),
        ready.map(({ item }) => item.account_id),
        skipRecurring,
      );
      setMonth(latestMonth(ready.flatMap(({ item }) => item.preview!.rows)));
      setDone(result);
      setItems(null);
      await onImported();
    });

  if (done) {
    const inserted = done.reduce((n, item) => n + (item.result?.inserted ?? 0), 0);
    const failed = done.filter((item) => item.error);
    const skipped = done.reduce((n, item) => n + (item.result?.recurring_skipped ?? 0), 0);
    return (
      <div role="status" className="bg-surface rounded-2xl p-5 text-sm sm:p-6">
        <p>
          {count(inserted, "lançamento novo", "lançamentos novos")} em{" "}
          {count(done.length - failed.length, "arquivo")}.
        </p>
        {skipped > 0 && <p>{recurringSkippedText(skipped)}</p>}
        {failed.map((item, index) => (
          <p key={index} className="text-loss">
            {byId.get(item.account_id)?.name ?? "Conta"}: {item.error}
          </p>
        ))}
        {month && inserted > 0 && (
          <button
            type="button"
            onClick={() => onSeeEntries(month)}
            className="text-brand mt-1 font-semibold hover:underline"
          >
            Ver os lançamentos de {formatMonthLong(month)}
          </button>
        )}
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-3">
        <button
          type="button"
          disabled={busy || limit !== null}
          onClick={() => void look(chosen)}
          className={PRIMARY}
        >
          {busy && !items ? "Lendo…" : `Ver prévia de ${count(files.length, "arquivo")}`}
        </button>
        {items && (
          <button
            type="button"
            disabled={busy || total === 0}
            onClick={() => void confirm()}
            className={PRIMARY}
          >
            {busy
              ? "Importando…"
              : `Importar ${count(total, "lançamento")} de ${count(ready.length, "arquivo")}`}
          </button>
        )}
      </div>
      <p role="alert" className="text-loss text-sm empty:hidden">
        {limit ?? message ?? ""}
      </p>
      {items && (
        <SkipRecurringOption
          matched={matched}
          checked={skipRecurring}
          onChange={setSkipRecurring}
        />
      )}
      {items && (
        <ul className="bg-surface divide-line divide-y rounded-2xl text-sm">
          {items.map((item, index) => {
            const account = byId.get(item.account_id);
            const name = files[index]?.name ?? `Arquivo ${index + 1}`;
            const preview = item.preview;
            const summary = preview ? batchFileSummary(preview.rows, skipRecurring) : null;
            const money = (value: string) =>
              account ? formatMoney(value, account.currency, hidden) : value;
            const problem = item.error
              ? item.error
              : item.needs_mapping
                ? "Planilha de formato novo: importe este arquivo sozinho para escolher as colunas."
                : preview?.account_mismatch
                  ? "É de outra conta: escolha a conta certa."
                  : preview?.kind_mismatch
                    ? "Fatura vai num cartão e extrato numa conta: escolha a conta certa."
                    : preview?.currency_mismatch
                      ? "A moeda é diferente da moeda da conta."
                      : preview?.already_imported
                        ? "Já foi importado (ou está repetido neste lote)."
                        : null;
            return (
              <li key={index} className="flex flex-col gap-2 px-4 py-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="min-w-0 font-medium break-all">{name}</span>
                  <select
                    aria-label={`Conta de ${name}`}
                    value={item.account_id}
                    disabled={busy}
                    onChange={(e) => {
                      const next = chosen.map((v, i) => (i === index ? e.target.value : v));
                      setChosen(next);
                      void look(next);
                    }}
                    className={`${FIELD} w-auto`}
                  >
                    {accounts.map((a) => (
                      <option key={a.id} value={a.id}>
                        {a.name}
                      </option>
                    ))}
                  </select>
                </div>
                {item.detected && (
                  <p className="text-muted text-xs">Conta reconhecida pelo número do arquivo.</p>
                )}
                {summary && summary.first && summary.last && (
                  <p>
                    <strong>{summary.fresh}</strong> {pick(summary.fresh, "novo", "novos")},{" "}
                    {count(summary.duplicates, "repetido")}
                    {summary.recurring > 0
                      ? `, ${count(summary.recurring, "linha")} ${pick(summary.recurring, "já lançada", "já lançadas")} por ${pick(summary.recurring, "um recorrente", "recorrentes")} (${skipRecurring ? pick(summary.recurring, "fica de fora", "ficam de fora") : pick(summary.recurring, "entra", "entram")})`
                      : ""}{" "}
                    · {formatDate(summary.first)} a {formatDate(summary.last)} · entradas{" "}
                    {money(summary.income)} · saídas {money(summary.expense)}
                  </p>
                )}
                {problem && <p className="text-loss">{problem}</p>}
                {!problem && preview?.rows.some((row) => row.transfer) && (
                  <p className="text-muted">
                    {count(
                      preview.rows.filter((row) => row.transfer).length,
                      "linha parece",
                      "linhas parecem",
                    )}{" "}
                    transferência entre as suas contas: confirme no Resumo depois de importar, para
                    não contar como gasto nem receita.
                  </p>
                )}
                {preview && preview.rows.length > 0 && (
                  <details>
                    <summary className="text-brand cursor-pointer font-medium">
                      Ver linhas ({preview.rows.length})
                    </summary>
                    <ul
                      tabIndex={0}
                      aria-label={`Linhas de ${name}`}
                      className="divide-line focus-visible:outline-brand mt-2 max-h-72 divide-y overflow-auto focus-visible:outline-2"
                    >
                      {preview.rows.map((row, i) => (
                        <li
                          key={i}
                          className={`flex flex-wrap justify-between gap-x-3 py-1 ${row.duplicate || (skipRecurring && row.recurring) ? "text-muted" : ""}`}
                        >
                          <span className="min-w-0 break-words">
                            <span className="tabular-nums">{formatDate(row.posted_on)}</span> ·{" "}
                            {row.description}
                            <span className="text-muted">
                              {" "}
                              ·{" "}
                              {row.category_id
                                ? (categories.get(row.category_id) ?? "Categoria")
                                : "sem categoria"}
                              {row.duplicate ? " · repetida" : ""}
                              {row.transfer ? " · parece transferência" : ""}
                              {row.recurring
                                ? ` · parece o recorrente «${row.recurring.description}» (${money(row.recurring.amount)})${skipRecurring ? " · fica de fora" : ""}`
                                : ""}
                            </span>
                          </span>
                          <span className="tabular-nums">{money(row.amount)}</span>
                        </li>
                      ))}
                    </ul>
                  </details>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
