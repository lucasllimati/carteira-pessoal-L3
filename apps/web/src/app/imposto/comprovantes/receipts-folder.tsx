"use client";

import Link from "next/link";
import { useCallback, useState } from "react";

import { Pulse } from "@/components/card";
import { LoadError } from "@/components/load-error";
import { usePortfolio } from "@/components/portfolio-provider";
import {
  BTN_LINK,
  BTN_PRIMARY,
  CARD,
  CARD_TITLE,
  FIELD,
  LABEL,
  NOTICE,
  SUBTITLE,
} from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { entryOf } from "@/lib/entry-name";
import { formatDate, formatMoney } from "@/lib/format";
import { todayIso } from "@/lib/forms";
import { askEntries } from "@/lib/open-entries";
import { count } from "@/lib/plural";
import { saveFile } from "@/lib/save-file";

/** Os gastos do ano com saúde, educação e previdência, e quais ainda não têm comprovante. */
export function ReceiptsFolder() {
  const { hidden } = usePortfolio();
  const current = Number(todayIso().slice(0, 4));
  const [year, setYear] = useState(current);
  return (
    <div className="flex max-w-3xl flex-col gap-6">
      <h1 className="sr-only">Comprovantes do ano</h1>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <Link href="/imposto" className={BTN_LINK}>
          Voltar para Imposto de renda
        </Link>
        <label className={LABEL}>
          Ano
          <select
            value={year}
            onChange={(event) => setYear(Number(event.target.value))}
            className={FIELD}
          >
            {Array.from({ length: 6 }, (_, index) => current - index).map((option) => (
              <option key={option} value={option}>
                {option}
              </option>
            ))}
          </select>
        </label>
      </div>
      <p className={NOTICE}>
        O app só junta os gastos das categorias Saúde, Educação e Previdência e os que têm a
        etiqueta “irpf”. Ele não diz o que é dedutível: confira as regras do ano ou pergunte a um
        contador.
      </p>
      <Year key={year} year={year} hidden={hidden} />
    </div>
  );
}

function Year({ year, hidden }: { year: number; hidden: boolean }) {
  const load = useCallback(() => api.getIrpfFolder(year), [year]);
  const { state, reload } = useResource(load);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  if (state.kind === "loading") {
    return <Pulse label="Juntando os gastos do ano…" className="bg-surface h-96 rounded-2xl" />;
  }

  async function download() {
    setBusy(true);
    setError("");
    try {
      saveFile(await api.downloadIrpfFolder(year));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu para baixar.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <p role="alert" className="text-loss text-sm empty:hidden">
        {error}
      </p>
      <FolderGroups
        groups={state.data}
        year={year}
        hidden={hidden}
        busy={busy}
        onDownload={() => void download()}
      />
    </>
  );
}

export function FolderGroups({
  groups,
  year,
  hidden,
  busy,
  onDownload,
}: {
  groups: api.FolderGroup[];
  year: number;
  hidden: boolean;
  busy: boolean;
  onDownload: () => void;
}) {
  if (groups.length === 0) {
    return <p className="text-muted text-sm">Nenhum gasto desses em {year}.</p>;
  }
  const entries = groups.flatMap((group) => group.entries);
  const missing = entries.filter((item) => item.receipts === 0).length;
  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="font-semibold">
          {missing === 0
            ? "Todos têm comprovante."
            : `Sem comprovante: ${missing} de ${count(entries.length, "gasto")}.`}
        </p>
        {missing < entries.length && (
          <button type="button" disabled={busy} onClick={onDownload} className={BTN_PRIMARY}>
            {busy ? "Juntando…" : "Baixar tudo (zip)"}
          </button>
        )}
      </div>
      {groups.map((group, index) => (
        <section key={group.name} aria-labelledby={`grupo-${index}`} className={CARD}>
          <div>
            <h2 id={`grupo-${index}`} className={CARD_TITLE}>
              {group.name}
            </h2>
            <p className={SUBTITLE}>{count(group.entries.length, "gasto")}</p>
          </div>
          <ul className="divide-line divide-y text-sm">
            {group.entries.map(({ entry, receipts }) => (
              <li key={entry.id} className="flex flex-wrap justify-between gap-3 py-2.5">
                <span className="min-w-0 flex-1 basis-52 break-words">
                  <Link
                    href="/financas?aba=lancamentos"
                    onClick={() =>
                      askEntries({
                        month: entry.posted_on.slice(0, 7),
                        search: entryOf(entry).name,
                      })
                    }
                    className="font-medium underline-offset-4 hover:underline"
                  >
                    {entryOf(entry).name}
                  </Link>
                  <span className="text-muted block">
                    {formatDate(entry.posted_on)} ·{" "}
                    {receipts === 0 ? "falta o comprovante" : count(receipts, "comprovante")}
                  </span>
                </span>
                <span className="tabular-nums">
                  {formatMoney(entry.amount.replace("-", ""), entry.currency, hidden)}
                </span>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </>
  );
}
