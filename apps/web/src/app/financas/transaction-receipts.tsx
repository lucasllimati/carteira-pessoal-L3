"use client";

import { useState } from "react";

import * as api from "@/lib/api";
import { formatBytes, RECEIPT_ACCEPT, receiptError } from "@/lib/receipts";

const LINK = "text-brand text-sm font-medium hover:underline";
// Safari/iOS e PWA abortam o download se o endereço do arquivo some logo após o clique.
const REVOKE_DOWNLOAD_AFTER_MS = 30_000;

const KIND_LABEL: Record<api.Receipt["kind"], string> = {
  pdf: "PDF",
  png: "Imagem PNG",
  jpeg: "Foto JPG",
  webp: "Imagem WebP",
};

function saveFile({ blob, fileName }: api.ExportedFile): void {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = fileName;
  link.hidden = true;
  document.body.append(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), REVOKE_DOWNLOAD_AFTER_MS);
}

/**
 * Comprovantes de um lançamento (PDF ou imagem, até 2 MB), guardados cifrados. Fechado,
 * é só um link; aberto, lista, baixa, envia e apaga. A lista só é pedida ao abrir.
 */
export function TransactionReceipts({ item }: { item: api.FinanceTransaction }) {
  const [list, setList] = useState<api.Receipt[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu certo.");
    } finally {
      setBusy(false);
    }
  }

  const reload = async () => setList(await api.listReceipts(item.id));

  if (list === null) {
    return (
      <div className="flex flex-wrap items-center gap-2 sm:basis-full">
        <button type="button" disabled={busy} onClick={() => void run(reload)} className={LINK}>
          Comprovantes<span className="sr-only"> de {item.description}</span>
        </button>
        {error && (
          <span role="alert" className="text-loss text-sm">
            {error}
          </span>
        )}
      </div>
    );
  }

  return (
    <section
      aria-label={`Comprovantes de ${item.description}`}
      className="bg-mist flex flex-col gap-2 rounded-xl p-3 text-sm sm:basis-full"
    >
      {list.length === 0 ? (
        <p className="text-muted">Nenhum comprovante. Anexe um PDF ou uma foto (até 2 MB).</p>
      ) : (
        <ul className="flex flex-col gap-1">
          {list.map((receipt) => (
            <li key={receipt.id} className="flex flex-wrap items-center justify-between gap-2">
              <span>
                {KIND_LABEL[receipt.kind]} · {formatBytes(receipt.size_bytes)}
              </span>
              <span className="flex gap-3">
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void run(async () => saveFile(await api.downloadReceipt(receipt)))}
                  className={LINK}
                >
                  Baixar
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() =>
                    void run(async () => {
                      await api.deleteReceipt(receipt.id);
                      await reload();
                    })
                  }
                  className={LINK}
                >
                  Apagar
                </button>
              </span>
            </li>
          ))}
        </ul>
      )}
      <div className="flex flex-wrap items-center gap-3">
        <label className={`${LINK} cursor-pointer focus-within:underline`}>
          Anexar comprovante
          <input
            type="file"
            accept={RECEIPT_ACCEPT}
            disabled={busy}
            className="sr-only"
            onChange={(event) => {
              const file = event.target.files?.[0];
              event.target.value = "";
              if (!file) return;
              const problem = receiptError(file);
              if (problem) {
                setError(problem);
                return;
              }
              void run(async () => {
                await api.addReceipt(item.id, file);
                await reload();
              });
            }}
          />
        </label>
        <button type="button" onClick={() => setList(null)} className="text-muted hover:underline">
          Fechar
        </button>
        {busy && (
          <span role="status" className="text-muted">
            Aguarde…
          </span>
        )}
      </div>
      {error && (
        <p role="alert" className="text-loss">
          {error}
        </p>
      )}
    </section>
  );
}
