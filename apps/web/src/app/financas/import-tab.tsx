"use client";

import { useConfirm } from "@/components/confirm-dialog";
import { useEffect, useId, useState } from "react";

import { LoadError } from "@/components/load-error";
import { FIELD, LABEL, PRIMARY } from "@/components/trade-form";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import {
  batchFileSummary,
  latestMonth,
  recurringSkippedText,
  rowStatus,
  type FinanceCategory,
} from "@/lib/finance";
import { formatDate, formatMoney, formatMonthLong } from "@/lib/format";
import { type ColumnKey, guessColumns } from "@/lib/guess-columns";
import { count, pick } from "@/lib/plural";
import { dropHeldFile, heldFile } from "@/lib/shared-file";

import { BatchImport } from "./batch-import";
import { RecurringNote, SkipRecurringOption } from "./skip-recurring";
import type { TabName } from "./finance-view";
import { CARD, ROW_ACTION } from "@/components/ui";

const dateTime = new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeStyle: "short" });

export function ImportTab({
  accounts,
  categories,
  hidden,
  onChanged,
  onOpen,
  onSeeEntries,
}: {
  accounts: api.FinanceAccount[];
  categories: FinanceCategory[];
  hidden: boolean;
  onChanged: () => Promise<void>;
  onOpen: (tab: TabName) => void;
  /** Abre os lançamentos no mês que acabou de entrar. */
  onSeeEntries: (month: string) => void;
}) {
  const ask = useConfirm();
  const active = accounts.filter((a) => !a.archived);
  const [accountId, setAccountId] = useState(active[0]?.id ?? "");
  // O arquivo pode ter vindo do "Compartilhar" do celular.
  const [received] = useState(() => heldFile("financas"));
  const [file, setFile] = useState<File | null>(received);
  useEffect(dropHeldFile, []);
  // Dois arquivos ou mais: o lote (`BatchImport`) cuida da prévia e da importação.
  const [batch, setBatch] = useState<File[]>([]);
  const [preview, setPreview] = useState<api.FinancePreview | null>(null);
  // Colunas da planilha escolhidas pela pessoa (null = as lembradas ou o modelo pronto).
  const [mapping, setMapping] = useState<api.TableMapping | null>(null);
  const [changing, setChanging] = useState(false);
  // A linha que um recorrente já lançou fica de fora, a menos que a pessoa desmarque.
  const [skipRecurring, setSkipRecurring] = useState(true);
  // As categorias que a planilha traz e a pessoa não tem.
  const [createCategories, setCreateCategories] = useState(true);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const [imported, setImported] = useState<string | null>(null);
  const imports = useResource(api.listFinanceImports);
  const fileId = useId();
  const names = new Map(accounts.map((a) => [a.id, a.name]));
  const categoryNames = new Map(categories.map((c) => [c.id, c.name]));
  const account = accounts.find((a) => a.id === accountId);

  if (active.length === 0) {
    return (
      <section className={`${CARD} items-start`}>
        <h2 className="font-display text-lg font-semibold">Primeiro, a conta</h2>
        <p className="text-muted text-sm">O extrato entra numa conta cadastrada.</p>
        <button type="button" onClick={() => onOpen("accounts")} className={PRIMARY}>
          Cadastrar conta
        </button>
      </section>
    );
  }

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setMessage(null);
    setImported(null);
    try {
      await action();
    } catch (err) {
      setMessage({ ok: false, text: err instanceof Error ? err.message : "Não deu certo." });
    } finally {
      setBusy(false);
    }
  }

  const look = () =>
    run(async () => {
      if (!file) return;
      setPreview(await api.previewStatement(accountId, file, mapping));
    });

  const confirm = () =>
    run(async () => {
      if (!file) return;
      const result = await api.importStatement(
        accountId,
        file,
        mapping ?? preview?.mapping,
        skipRecurring,
        createCategories && (preview?.new_categories?.length ?? 0) > 0,
      );
      setImported(result.inserted > 0 && preview ? latestMonth(preview.rows) : null);
      setPreview(null);
      setFile(null);
      setMessage({
        ok: true,
        text: result.already_imported
          ? "Este arquivo já tinha sido importado nesta conta: nada mudou."
          : importedText(result),
      });
      await Promise.all([imports.reload(), onChanged()]);
    });

  const summary = preview ? batchFileSummary(preview.rows, skipRecurring) : null;
  const fresh = summary?.fresh ?? 0;
  const matched = summary?.recurring ?? 0;
  // A planilha da própria pessoa também completa o que já está no app.
  const history = Boolean(preview?.mapping?.category || preview?.mapping?.title);
  const completes = history && skipRecurring ? matched : 0;
  const missing = preview?.new_categories ?? [];
  const blocked =
    preview !== null &&
    (preview.account_mismatch || preview.currency_mismatch || preview.kind_mismatch);

  return (
    <div className="flex flex-col gap-8">
      <section aria-labelledby="fin-import" className="flex flex-col gap-4">
        <div>
          <h2 id="fin-import" className="font-display text-lg font-semibold">
            Importar extrato ou fatura
          </h2>
          <p className="text-muted text-sm">
            No app ou site do banco, exporte o extrato da conta ou a fatura do cartão em OFX
            (Money/Quicken), CSV ou Excel. Na primeira planilha de uma conta você escolhe as colunas
            (o Nubank já é reconhecido); elas ficam lembradas. Importar o mesmo período de novo não
            duplica nada.
          </p>
        </div>
        {received && file === received && (
          <p className="bg-mist rounded-xl p-3 text-sm break-words">
            Recebido: <strong>{received.name}</strong>. Escolha a conta e veja a prévia.
          </p>
        )}
        <div className="flex flex-wrap items-end gap-3">
          <label className={LABEL}>
            Conta
            <select
              value={accountId}
              onChange={(e) => {
                setAccountId(e.target.value);
                setPreview(null);
              }}
              className={FIELD}
            >
              {active.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name}
                </option>
              ))}
            </select>
          </label>
          <label className={LABEL} htmlFor={fileId}>
            Arquivos (um ou vários)
            <input
              id={fileId}
              type="file"
              multiple
              accept=".ofx,.OFX,.csv,.CSV,.xlsx,.XLSX,application/x-ofx,text/csv"
              onChange={(e) => {
                const chosen = Array.from(e.target.files ?? []);
                setFile(chosen.length === 1 ? chosen[0] : null);
                setBatch(chosen.length > 1 ? chosen : []);
                setMessage(null);
                setPreview(null);
                setMapping(null);
                setChanging(false);
                setSkipRecurring(true);
              }}
              className={`${FIELD} max-w-full`}
            />
          </label>
          {batch.length === 0 && (
            <button
              type="button"
              disabled={!file || busy}
              onClick={() => void look()}
              className={PRIMARY}
            >
              {busy && !preview ? "Lendo…" : "Ver prévia"}
            </button>
          )}
        </div>
        <p
          role="status"
          className={`text-sm empty:hidden ${message?.ok === false ? "text-loss" : "text-ink"}`}
        >
          {message?.text ?? ""}
        </p>
        {imported && (
          <button
            type="button"
            onClick={() => onSeeEntries(imported)}
            className="text-brand self-start text-sm font-semibold hover:underline"
          >
            Ver os lançamentos de {formatMonthLong(imported)}
          </button>
        )}

        {batch.length > 0 && (
          <BatchImport
            key={`${accountId}-${batch.map((f) => `${f.name}:${f.size}`).join("|")}`}
            files={batch}
            defaultAccount={accountId}
            accounts={active}
            categories={categoryNames}
            hidden={hidden}
            onSeeEntries={onSeeEntries}
            onImported={async () => {
              await Promise.all([imports.reload(), onChanged()]);
            }}
          />
        )}

        {preview && (preview.needs_mapping || changing) && (
          <MappingForm
            headers={preview.headers}
            sample={preview.sample}
            initial={preview.mapping}
            hidden={hidden}
            busy={busy}
            onChoose={(chosen) =>
              void run(async () => {
                if (!file) return;
                setMapping(chosen);
                setChanging(false);
                setPreview(await api.previewStatement(accountId, file, chosen));
              })
            }
          />
        )}
        {preview && !preview.needs_mapping && !changing && (
          <div className={CARD}>
            {preview.origin === "table" && (
              <button
                type="button"
                onClick={() => setChanging(true)}
                className="text-brand self-start text-sm font-medium hover:underline"
              >
                Trocar colunas
              </button>
            )}
            {preview.kind_mismatch && (
              <p className="text-loss text-sm">
                {account?.kind === "credit_card"
                  ? "Este arquivo é o extrato de uma conta: importe numa conta, não no cartão."
                  : "Este arquivo é a fatura de um cartão: importe num cartão (cadastre em Contas)."}
              </p>
            )}
            {preview.already_imported && (
              <p className="text-sm">Este arquivo já foi importado nesta conta.</p>
            )}
            {preview.account_mismatch && (
              <p className="text-loss text-sm">
                Este extrato é de outra conta
                {preview.other_account_id
                  ? `: parece ser de ${names.get(preview.other_account_id) ?? "outra conta sua"}`
                  : ""}
                . Escolha a conta certa acima.
                {preview.other_account_id && (
                  <button
                    type="button"
                    onClick={() => {
                      setAccountId(preview.other_account_id ?? accountId);
                      setPreview(null);
                    }}
                    className="text-brand ml-2 font-medium hover:underline"
                  >
                    Usar {names.get(preview.other_account_id) ?? "essa conta"}
                  </button>
                )}
              </p>
            )}
            {preview.currency_mismatch && (
              <p className="text-loss text-sm">A moeda do extrato é diferente da moeda da conta.</p>
            )}
            {preview.bank_balance && account && (
              <p className="text-muted text-sm">
                Saldo informado pelo banco:{" "}
                {formatMoney(preview.bank_balance, account.currency, hidden)}
                {preview.bank_balance_date ? ` em ${formatDate(preview.bank_balance_date)}` : ""}.
              </p>
            )}
            <p className="text-sm">
              <strong>{fresh}</strong> {pick(fresh, "novo", "novos")} de{" "}
              {count(preview.rows.length, "lido")}
              {preview.errors.length > 0
                ? `; ${count(preview.errors.length, "linha com problema", "linhas com problema")}`
                : ""}
              {matched > 0 && skipRecurring
                ? `; ${matched} ${pick(matched, "fica", "ficam")} de fora`
                : ""}
              .
            </p>
            <SkipRecurringOption
              matched={matched}
              checked={skipRecurring}
              onChange={setSkipRecurring}
            />
            {completes > 0 && (
              <p className="text-muted text-sm">
                Quem fica de fora não se repete: ganha a categoria, a subcategoria e o nome da
                planilha, se ainda não tiver os seus.
              </p>
            )}
            {missing.length > 0 && (
              <label className="flex items-start gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={createCategories}
                  onChange={(e) => setCreateCategories(e.target.checked)}
                  className="mt-1"
                />
                <span>
                  Criar {pick(missing.length, "a categoria que falta", "as categorias que faltam")}:{" "}
                  <strong className="font-semibold">{missing.join(", ")}</strong>
                </span>
              </label>
            )}
            <div
              className="focus-visible:outline-brand max-h-96 overflow-auto focus-visible:outline-2"
              tabIndex={0}
              role="region"
              aria-label="Linhas do extrato"
            >
              <table className="w-full text-sm">
                <caption className="sr-only">Prévia do extrato</caption>
                <thead className="text-muted text-left text-xs">
                  <tr>
                    <th scope="col" className="py-1 pr-2 font-medium">
                      Data
                    </th>
                    <th scope="col" className="py-1 pr-2 font-medium">
                      Descrição
                    </th>
                    <th scope="col" className="py-1 pr-2 text-right font-medium">
                      Valor
                    </th>
                    <th scope="col" className="py-1 pr-2 font-medium">
                      Categoria
                    </th>
                    <th scope="col" className="py-1 font-medium">
                      Situação
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-line divide-y">
                  {preview.rows.map((row, index) => (
                    <tr
                      key={index}
                      className={
                        row.duplicate || (skipRecurring && row.recurring) ? "text-muted" : ""
                      }
                    >
                      <td className="py-1.5 pr-2 whitespace-nowrap tabular-nums">
                        {formatDate(row.posted_on)}
                      </td>
                      <td className="py-1.5 pr-2">
                        {row.description}
                        {row.recurring && account && (
                          <RecurringNote
                            match={row.recurring}
                            currency={account.currency}
                            hidden={hidden}
                          />
                        )}
                      </td>
                      <td className="py-1.5 pr-2 text-right whitespace-nowrap tabular-nums">
                        {account ? formatMoney(row.amount, account.currency, hidden) : row.amount}
                      </td>
                      <td className="py-1.5 pr-2">
                        {row.category_id
                          ? (categoryNames.get(row.category_id) ?? "—")
                          : row.category_name && createCategories
                            ? `${row.category_name} (nova)`
                            : "—"}
                        {row.automatic && <span className="text-muted"> (automático)</span>}
                      </td>
                      <td className="py-1.5">{rowStatus(row, skipRecurring)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {preview.errors.length > 0 && (
              <ul className="text-muted text-xs">
                {preview.errors.map((error) => (
                  <li key={error.line}>
                    {preview.origin === "table" ? "Linha" : "Lançamento"} {error.line}:{" "}
                    {error.message}
                  </li>
                ))}
              </ul>
            )}
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                disabled={busy || blocked || preview.already_imported || fresh + completes === 0}
                onClick={() => void confirm()}
                className={PRIMARY}
              >
                {busy
                  ? "Importando…"
                  : fresh === 0 && completes > 0
                    ? `Completar ${count(completes, "lançamento")}`
                    : `Importar ${count(fresh, "lançamento")}`}
              </button>
              <button
                type="button"
                onClick={() => setPreview(null)}
                className="text-muted rounded-full px-4 py-2 text-sm font-medium hover:underline"
              >
                Cancelar
              </button>
            </div>
          </div>
        )}
      </section>

      <section aria-labelledby="fin-imports" className="flex flex-col gap-3">
        <h2 id="fin-imports" className="font-display text-lg font-semibold">
          Extratos importados
        </h2>
        {imports.state.kind === "error" && (
          <LoadError message={imports.state.message} onRetry={imports.reload} />
        )}
        {imports.state.kind === "ready" &&
          (imports.state.data.length === 0 ? (
            <p className="text-muted text-sm">Nenhum extrato importado ainda.</p>
          ) : (
            <ul className="bg-surface divide-line divide-y rounded-2xl text-sm">
              {imports.state.data.map((item) => (
                <li
                  key={item.id}
                  className="flex flex-wrap items-center justify-between gap-2 px-3 py-2"
                >
                  <span className="min-w-0">
                    <span className="font-medium">{item.file_name}</span>
                    <span className="text-muted">
                      {" "}
                      · {names.get(item.account_id) ?? "Conta"} ·{" "}
                      {dateTime.format(new Date(item.created_at))} · {item.rows_inserted} de{" "}
                      {item.rows_read} novos
                    </span>
                  </span>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => {
                      void ask(
                        `Desfazer a importação de ${item.file_name}? Os lançamentos que ela trouxe saem, inclusive as categorias escolhidas neles.`,
                        { confirmLabel: "Desfazer", title: "Desfazer importação" },
                      ).then((yes) => {
                        if (yes)
                          void run(async () => {
                            await api.undoFinanceImport(item.id);
                            setMessage({ ok: true, text: "Importação desfeita." });
                            await Promise.all([imports.reload(), onChanged()]);
                          });
                      });
                    }}
                    className={ROW_ACTION}
                  >
                    Desfazer
                  </button>
                </li>
              ))}
            </ul>
          ))}
      </section>
    </div>
  );
}

/** O que a importação fez, em uma ou duas frases. */
export function importedText(result: api.FinanceImportResult): string {
  const { inserted, duplicates, categorized, automatic = 0, completed = 0 } = result;
  return [
    `${count(inserted, "lançamento novo", "lançamentos novos")}, ${duplicates} já ${pick(duplicates, "existia", "existiam")}; ${categorized} com categoria.`,
    automatic > 0 &&
      `Em ${automatic}, o app pôs a que você sempre usa: ${pick(automatic, "está marcado", "estão marcados")} como automático e dá para desfazer.`,
    completed > 0 &&
      `${count(completed, "que já estava", "que já estavam")} no app ${pick(completed, "ganhou", "ganharam")} a categoria ou o nome da planilha.`,
    result.recurring_skipped > completed &&
      recurringSkippedText(result.recurring_skipped - completed),
  ]
    .filter(Boolean)
    .join(" ");
}

const NONE = "";

/** Escolher as colunas da planilha (primeira vez numa conta, formato desconhecido). */
function MappingForm({
  headers,
  sample,
  initial,
  hidden,
  busy,
  onChoose,
}: {
  headers: string[];
  sample: string[][];
  initial: api.TableMapping | null;
  hidden: boolean;
  busy: boolean;
  onChoose: (mapping: api.TableMapping) => void;
}) {
  // Sem escolha guardada, o nome da coluna já diz quase tudo; a prévia vem antes de gravar.
  const [found] = useState(() => (initial ? {} : guessColumns(headers)));
  const [values, setValues] = useState({
    date: initial?.date ?? found.date ?? headers[0] ?? NONE,
    description: initial?.description ?? found.description ?? headers[1] ?? NONE,
    split: initial
      ? Boolean(initial.debit && initial.credit)
      : Boolean(!found.amount && found.debit && found.credit),
    amount: initial?.amount ?? found.amount ?? headers[2] ?? NONE,
    debit: initial?.debit ?? found.debit ?? NONE,
    credit: initial?.credit ?? found.credit ?? NONE,
    identifier: initial?.identifier ?? found.identifier ?? NONE,
    category: initial?.category ?? found.category ?? NONE,
    subcategory: initial?.subcategory ?? found.subcategory ?? NONE,
    title: initial?.title ?? found.title ?? NONE,
    installment: initial?.installment ?? found.installment ?? NONE,
    installments: initial?.installments ?? found.installments ?? NONE,
    date_format: (initial?.date_format ?? "dmy") as "dmy" | "ymd",
    invert: initial?.invert ?? false,
  });
  const set = (key: keyof typeof values) => (e: { target: { value: string } }) =>
    setValues((current) => ({ ...current, [key]: e.target.value }));
  const column = (label: string, key: ColumnKey) => (
    <label className={LABEL}>
      {label}
      <select value={values[key]} onChange={set(key)} className={FIELD}>
        <option value={NONE}>—</option>
        {headers.map((header) => (
          <option key={header} value={header}>
            {header}
          </option>
        ))}
      </select>
    </label>
  );
  const [own] = useState(Boolean(values.category || values.title || values.installment));
  const ready =
    values.date &&
    values.description &&
    (values.split ? values.debit && values.credit : values.amount);

  return (
    <form
      aria-label="Colunas da planilha"
      className={CARD}
      onSubmit={(e) => {
        e.preventDefault();
        onChoose({
          date: values.date,
          description: values.description,
          amount: values.split ? null : values.amount,
          debit: values.split ? values.debit : null,
          credit: values.split ? values.credit : null,
          identifier: values.identifier || null,
          category: values.category || null,
          subcategory: values.subcategory || null,
          title: values.title || null,
          installment: values.installment || null,
          installments: values.installments || null,
          date_format: values.date_format,
          invert: values.split ? false : values.invert,
        });
      }}
    >
      <div>
        <h3 className="font-semibold">Quais colunas são o quê?</h3>
        <p className="text-muted text-sm">
          Formato novo para esta conta: escolha uma vez e as colunas ficam lembradas.
        </p>
      </div>
      <div
        className="focus-visible:outline-brand max-h-48 overflow-auto rounded-lg focus-visible:outline-2"
        tabIndex={0}
        role="region"
        aria-label="Primeiras linhas da planilha"
      >
        <table className="w-full text-xs">
          <caption className="sr-only">Primeiras linhas da planilha</caption>
          <thead className="text-muted text-left">
            <tr>
              {headers.map((header) => (
                <th key={header} scope="col" className="py-1 pr-3 font-medium">
                  {header}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-line divide-y">
            {sample.map((row, index) => (
              <tr key={index}>
                {row.map((cell, j) => (
                  <td key={j} className="py-1 pr-3 whitespace-nowrap">
                    {hidden && /\d/.test(cell) ? "•••" : cell}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="grid gap-3 sm:grid-cols-3">
        {column("Data", "date")}
        {column("Descrição", "description")}
        <label className={LABEL}>
          Formato da data
          <select value={values.date_format} onChange={set("date_format")} className={FIELD}>
            <option value="dmy">31/12/2026</option>
            <option value="ymd">2026-12-31</option>
          </select>
        </label>
      </div>
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-1 text-sm font-medium">Valor</legend>
        <label className="flex items-center gap-2 text-sm">
          <input
            type="radio"
            name="value-mode"
            checked={!values.split}
            onChange={() => setValues({ ...values, split: false })}
          />
          Uma coluna com o valor
        </label>
        <label className="flex items-center gap-2 text-sm">
          <input
            type="radio"
            name="value-mode"
            checked={values.split}
            onChange={() => setValues({ ...values, split: true })}
          />
          Débito e crédito em colunas separadas
        </label>
      </fieldset>
      <div className="grid gap-3 sm:grid-cols-3">
        {values.split ? (
          <>
            {column("Débito (saída)", "debit")}
            {column("Crédito (entrada)", "credit")}
          </>
        ) : (
          column("Valor", "amount")
        )}
      </div>
      {!values.split && (
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={values.invert}
            onChange={(e) => setValues({ ...values, invert: e.target.checked })}
          />
          Gasto aparece positivo na planilha (comum em faturas de cartão)
        </label>
      )}
      <div className="grid gap-3 sm:grid-cols-3">
        {column("Identificador da linha (opcional)", "identifier")}
      </div>
      <details open={own} className="border-line border-y">
        <summary className="focus-visible:outline-brand flex min-h-12 cursor-pointer items-center text-sm font-semibold focus-visible:outline-2">
          É a sua própria planilha de gastos?
        </summary>
        <div className="flex flex-col gap-3 pb-4">
          <p className="text-muted text-sm">
            Traga também o que você já anotou em cada compra. O que já está no app não entra de
            novo: só ganha o que faltava.
          </p>
          <div className="grid gap-3 sm:grid-cols-3">
            {column("Categoria", "category")}
            {column("Subcategoria", "subcategory")}
            {column("Loja ou nome", "title")}
            {column("Parcela (5 ou 5/10)", "installment")}
            {column("Total de parcelas", "installments")}
          </div>
        </div>
      </details>
      <button type="submit" disabled={busy || !ready} className={`${PRIMARY} self-start`}>
        Ver prévia com estas colunas
      </button>
    </form>
  );
}
