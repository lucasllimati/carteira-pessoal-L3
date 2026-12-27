"use client";

import { useId, useState } from "react";

import { BTN_PRIMARY, BTN_SECONDARY, FIELD_BASE, LABEL, NOTICE, ROW_LINK } from "@/components/ui";
import * as api from "@/lib/api";
import { count, pick } from "@/lib/plural";

const STATUS: Record<api.RuleTableLine["status"], string> = {
  new: "Nova",
  new_category: "Nova, com categoria a criar",
  exists: "Já tem regra: fica como está",
  repeated: "Repetida: vale a primeira",
  invalid: "Fica de fora",
};

/** Colar da planilha as palavras-chave com a categoria de cada uma: todas viram regra juntas. */
export function RuleTable({
  onSaved,
  onCancel,
}: {
  onSaved: (text: string) => Promise<void>;
  onCancel: () => void;
}) {
  const key = useId();
  const [text, setText] = useState("");
  const [preview, setPreview] = useState<api.RuleTablePreview | null>(null);
  const [create, setCreate] = useState(true);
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

  const lines = preview?.lines ?? [];
  const ready = lines.filter((l) => l.status === "new" || l.status === "new_category");
  // Sem criar a categoria, a linha fica de fora; se só falta a subcategoria, a regra entra.
  const known = new Set(preview?.new_categories ?? []);
  const size = create
    ? ready.length
    : ready.filter((l) => l.status === "new" || !hasNewCategory(l, known)).length;

  return (
    <form
      aria-label="Colar várias regras"
      className="bg-surface flex flex-col gap-4 rounded-2xl p-5"
      onSubmit={(event) => {
        event.preventDefault();
        void run(async () => setPreview(await api.previewRuleTable(text)));
      }}
    >
      <label className={LABEL}>
        Cole as linhas da sua planilha
        <textarea
          value={text}
          rows={6}
          maxLength={100_000}
          aria-describedby={`${key}-ajuda`}
          onChange={(e) => {
            setText(e.target.value);
            setPreview(null);
          }}
          placeholder={"uber\tTransporte\npetz\tPets"}
          className={`${FIELD_BASE} w-full font-mono`}
        />
      </label>
      <p id={`${key}-ajuda`} className="text-muted -mt-2 text-sm">
        Uma regra por linha, nesta ordem: palavra-chave, categoria, subcategoria, loja e etiqueta.
        Só as duas primeiras são obrigatórias. Se copiar o cabeçalho junto, a ordem pode ser outra.
      </p>
      <p role="alert" className="text-loss text-sm empty:hidden">
        {error ?? ""}
      </p>
      {preview === null && (
        <div className="flex flex-wrap gap-3">
          <button type="submit" disabled={busy || text.trim() === ""} className={BTN_PRIMARY}>
            {busy ? "Lendo…" : "Ver prévia"}
          </button>
          <button type="button" onClick={onCancel} className={ROW_LINK}>
            Cancelar
          </button>
        </div>
      )}
      {preview !== null && (
        <>
          <p role="status" className={NOTICE}>
            {count(ready.length, "regra nova", "regras novas")} de {count(lines.length, "linha")}.{" "}
            {preview.changed > 0
              ? `${count(preview.changed, "lançamento muda", "lançamentos mudam")} de categoria.`
              : "Nenhum lançamento de hoje muda de categoria: valem para os próximos."}
          </p>
          {preview.new_categories.length > 0 && (
            <label className="flex items-start gap-3 text-sm">
              <input
                type="checkbox"
                checked={create}
                onChange={(e) => setCreate(e.target.checked)}
                className="accent-brand mt-0.5 size-4 shrink-0"
              />
              <span>
                Criar {pick(preview.new_categories.length, "a que falta", "as que faltam")}:{" "}
                <strong className="font-semibold">{preview.new_categories.join(", ")}</strong>
              </span>
            </label>
          )}
          <div
            className="focus-visible:outline-brand max-h-80 overflow-auto focus-visible:outline-2"
            tabIndex={0}
            role="region"
            aria-label="Linhas coladas"
          >
            <table className="w-full text-sm">
              <caption className="sr-only">O que cada linha vira</caption>
              <thead className="text-muted text-left text-xs">
                <tr>
                  <th scope="col" className="py-1 pr-3 font-medium">
                    Contém
                  </th>
                  <th scope="col" className="py-1 pr-3 font-medium">
                    Vira
                  </th>
                  <th scope="col" className="py-1 font-medium">
                    Situação
                  </th>
                </tr>
              </thead>
              <tbody className="divide-line divide-y">
                {lines.map((line) => (
                  <tr key={line.line}>
                    <td className="py-1.5 pr-3 font-medium break-words">{line.pattern || "—"}</td>
                    <td className="py-1.5 pr-3 break-words">
                      {[
                        line.category,
                        line.subcategory,
                        line.title && `“${line.title}”`,
                        line.tag && `#${line.tag}`,
                      ]
                        .filter(Boolean)
                        .join(" · ") || "—"}
                    </td>
                    <td className="text-muted py-1.5">{line.message || STATUS[line.status]}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="flex flex-wrap gap-3">
            <button
              type="button"
              disabled={busy || size === 0}
              onClick={() =>
                void run(async () => {
                  const made = await api.createRuleTable(text, create);
                  await onSaved(
                    `${count(made.created, "regra criada", "regras criadas")}: ${count(made.recategorized, "lançamento mudou", "lançamentos mudaram")} de categoria.`,
                  );
                })
              }
              className={BTN_PRIMARY}
            >
              {busy ? "Criando…" : `Criar ${count(size, "regra")}`}
            </button>
            <button type="button" onClick={() => setPreview(null)} className={BTN_SECONDARY}>
              Mudar o texto
            </button>
          </div>
        </>
      )}
    </form>
  );
}

const hasNewCategory = (line: api.RuleTableLine, missing: ReadonlySet<string>) =>
  [...missing].some((name) => name.toLowerCase() === line.category.toLowerCase());
