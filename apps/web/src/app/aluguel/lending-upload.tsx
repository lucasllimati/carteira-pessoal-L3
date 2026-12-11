"use client";

import { useId, useState } from "react";

import { PasswordInput } from "@/components/password-input";
import { FIELD, LABEL, PRIMARY } from "@/components/trade-form";
import * as api from "@/lib/api";
import { batchLimit } from "@/lib/brokerage";
import { fileProblems, savedMessage, sheetNotes } from "@/lib/lending";

type Done = { message: string; notes: string[] };

/** Envio das notas de empréstimo: grava direto (nada na carteira muda). */
export function LendingUpload({
  offline,
  onSaved,
}: {
  offline: boolean;
  onSaved: () => Promise<void>;
}) {
  const [files, setFiles] = useState<File[]>([]);
  const [formVersion, setFormVersion] = useState(0);
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<Done | null>(null);
  const id = useId();
  const limit = batchLimit(files);

  async function send(event: React.FormEvent) {
    event.preventDefault();
    if (files.length === 0 || limit) return;
    setBusy(true);
    setError(null);
    setDone(null);
    try {
      const result = await api.uploadLendingNotes(files, password);
      const names = files.map((file) => file.name);
      setDone({
        message: savedMessage(result),
        notes: [...fileProblems(result, names), ...sheetNotes(result, names)],
      });
      // Com algum arquivo recusado, a escolha e a senha ficam para tentar de novo
      // (reenviar o que já entrou não duplica).
      if (!result.files.some((file) => file.error)) {
        setFiles([]);
        setPassword("");
        setFormVersion((version) => version + 1);
      }
      await onSaved();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Erro inesperado.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section
      aria-labelledby={`${id}-title`}
      className="bg-surface flex flex-col gap-4 rounded-2xl p-5 sm:p-6"
    >
      <div>
        <h2 id={`${id}-title`} className="font-display text-lg font-semibold">
          Enviar notas de empréstimo (PDF)
        </h2>
        <p className="text-muted mt-1 max-w-prose text-sm">
          Baixe no site da corretora. Pode escolher vários arquivos; a mesma nota não entra duas
          vezes e os PDFs não são guardados.
        </p>
      </div>
      <form
        onSubmit={(event) => void send(event)}
        className="grid items-start gap-3 sm:grid-cols-2"
      >
        <label className={LABEL}>
          Arquivos das notas de empréstimo
          <input
            key={formVersion}
            type="file"
            multiple
            accept="application/pdf,.pdf"
            disabled={offline}
            onChange={(event) => {
              setFiles(Array.from(event.target.files ?? []));
              setError(null);
              setDone(null);
            }}
            className={FIELD}
          />
        </label>
        <div className={LABEL}>
          <label htmlFor={`${id}-password`}>Senha do PDF (se pedir)</label>
          <PasswordInput
            id={`${id}-password`}
            autoComplete="off"
            maxLength={128}
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            aria-describedby={`${id}-hint`}
            className={FIELD}
          />
          <span id={`${id}-hint`} className="text-muted text-xs font-normal">
            A mesma senha vale para todos os arquivos. Só serve para abri-los e não é guardada.
          </span>
        </div>
        <button
          type="submit"
          className={`${PRIMARY} justify-self-start disabled:opacity-60`}
          disabled={files.length === 0 || limit !== null || offline || busy}
        >
          {busy ? "Lendo…" : "Ler e gravar"}
        </button>
      </form>
      {/* Fica sempre na árvore (o leitor de tela precisa dela antes do aviso). */}
      <div aria-live="polite" className="flex flex-col gap-2 text-sm empty:-mt-4">
        {(error ?? limit) && (
          <p role="alert" className="border-loss/40 text-loss rounded-xl border p-3">
            {error ?? limit}
          </p>
        )}
        {done && <p className="bg-mist rounded-xl p-3">{done.message}</p>}
        {done && done.notes.length > 0 && (
          <ul className="bg-warn-bg text-warn-ink flex flex-col gap-1 rounded-xl p-3">
            {done.notes.map((note) => (
              <li key={note} className="break-words">
                {note}
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}
