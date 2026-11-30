"use client";

import { useId, useState } from "react";

import { LoadError } from "@/components/load-error";
import { FIELD, LABEL, PRIMARY } from "@/components/trade-form";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import type { FinanceCategory } from "@/lib/finance";
import { formatDate, formatMoney } from "@/lib/format";

import type { TabName } from "./finance-view";

const dateTime = new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeStyle: "short" });

export function ImportTab({
  accounts,
  categories,
  hidden,
  onChanged,
  onOpen,
}: {
  accounts: api.FinanceAccount[];
  categories: FinanceCategory[];
  hidden: boolean;
  onChanged: () => Promise<void>;
  onOpen: (tab: TabName) => void;
}) {
  const active = accounts.filter((a) => !a.archived);
  const [accountId, setAccountId] = useState(active[0]?.id ?? "");
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<api.FinancePreview | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const imports = useResource(api.listFinanceImports);
  const fileId = useId();
  const names = new Map(accounts.map((a) => [a.id, a.name]));
  const categoryNames = new Map(categories.map((c) => [c.id, c.name]));
  const account = accounts.find((a) => a.id === accountId);

  if (active.length === 0) {
    return (
      <section className="bg-surface border-line flex flex-col items-start gap-3 rounded-2xl border p-6">
        <h2 className="text-lg font-semibold">Primeiro, a conta</h2>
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
      setPreview(await api.previewStatement(accountId, file));
    });

  const confirm = () =>
    run(async () => {
      if (!file) return;
      const result = await api.importStatement(accountId, file);
      setPreview(null);
      setFile(null);
      setMessage({
        ok: true,
        text: result.already_imported
          ? "Este arquivo já tinha sido importado nesta conta: nada mudou."
          : `${result.inserted} lançamento(s) novo(s), ${result.duplicates} já existiam; ${result.categorized} com categoria pelas regras.`,
      });
      await Promise.all([imports.reload(), onChanged()]);
    });

  const fresh = preview ? preview.rows.filter((row) => !row.duplicate).length : 0;
  const blocked = preview !== null && (preview.account_mismatch || preview.currency_mismatch);

  return (
    <div className="flex flex-col gap-8">
      <section aria-labelledby="fin-import" className="flex flex-col gap-4">
        <div>
          <h2 id="fin-import" className="font-semibold">
            Importar extrato OFX
          </h2>
          <p className="text-muted max-w-prose text-sm">
            No app ou site do banco, exporte o extrato da conta em OFX (Money/Quicken). Importar o
            mesmo período de novo não duplica nada. Cartão de crédito e planilhas chegam na próxima
            etapa.
          </p>
        </div>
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
            Arquivo
            <input
              id={fileId}
              type="file"
              accept=".ofx,.OFX,application/x-ofx"
              onChange={(e) => {
                setFile(e.target.files?.[0] ?? null);
                setPreview(null);
              }}
              className="text-sm"
            />
          </label>
          <button
            type="button"
            disabled={!file || busy}
            onClick={() => void look()}
            className={PRIMARY}
          >
            {busy && !preview ? "Lendo…" : "Ver prévia"}
          </button>
        </div>
        <p
          role="status"
          className={`text-sm empty:hidden ${message?.ok === false ? "text-loss" : "text-ink"}`}
        >
          {message?.text ?? ""}
        </p>

        {preview && (
          <div className="bg-surface border-line flex flex-col gap-3 rounded-2xl border p-4">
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
              <strong>{fresh}</strong> novo(s) de {preview.rows.length} lido(s)
              {preview.errors.length > 0 ? `; ${preview.errors.length} linha(s) com problema` : ""}.
            </p>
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
                    <tr key={index} className={row.duplicate ? "text-muted" : ""}>
                      <td className="py-1.5 pr-2 whitespace-nowrap tabular-nums">
                        {formatDate(row.posted_on)}
                      </td>
                      <td className="py-1.5 pr-2">{row.description}</td>
                      <td className="py-1.5 pr-2 text-right whitespace-nowrap tabular-nums">
                        {account ? formatMoney(row.amount, account.currency, hidden) : row.amount}
                      </td>
                      <td className="py-1.5 pr-2">
                        {row.category_id ? (categoryNames.get(row.category_id) ?? "—") : "—"}
                      </td>
                      <td className="py-1.5">{row.duplicate ? "já existe" : "nova"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {preview.errors.length > 0 && (
              <ul className="text-muted text-xs">
                {preview.errors.map((error) => (
                  <li key={error.line}>
                    Lançamento {error.line}: {error.message}
                  </li>
                ))}
              </ul>
            )}
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                disabled={busy || blocked || preview.already_imported || fresh === 0}
                onClick={() => void confirm()}
                className={PRIMARY}
              >
                {busy ? "Importando…" : `Importar ${fresh} lançamento(s)`}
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
        <h2 id="fin-imports" className="font-semibold">
          Extratos importados
        </h2>
        {imports.state.kind === "error" && (
          <LoadError message={imports.state.message} onRetry={imports.reload} />
        )}
        {imports.state.kind === "ready" &&
          (imports.state.data.length === 0 ? (
            <p className="text-muted text-sm">Nenhum extrato importado ainda.</p>
          ) : (
            <ul className="bg-surface border-line divide-line divide-y rounded-2xl border text-sm">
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
                      if (
                        window.confirm(
                          `Desfazer a importação de ${item.file_name}? Os lançamentos que ela trouxe saem, inclusive as categorias escolhidas neles.`,
                        )
                      )
                        void run(async () => {
                          await api.undoFinanceImport(item.id);
                          setMessage({ ok: true, text: "Importação desfeita." });
                          await Promise.all([imports.reload(), onChanged()]);
                        });
                    }}
                    className="border-line hover:bg-mist focus-visible:outline-brand rounded-full border px-3 py-1.5 font-medium focus-visible:outline-2"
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
