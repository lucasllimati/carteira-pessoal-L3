"use client";

import { useMemo, useState } from "react";

import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { formatMoney } from "@/lib/format";
import { duration } from "@/lib/planning";
import { type ScenarioSummary, summarize, toFields, toInputs } from "@/lib/saved-scenarios";
import type { SimulatorFields } from "@/lib/simulator-form";

import { LoadError } from "./load-error";
import {
  BTN_LINK,
  BTN_PRIMARY,
  BTN_SECONDARY,
  CARD,
  CARD_TITLE,
  FIELD,
  LABEL,
  SUBTITLE,
} from "./ui";

const brl = (value: string) => formatMoney(value, "BRL");

/**
 * Cenários guardados: dá nome ao que está na tela e compara com os outros, lado a lado. Só as
 * premissas ficam na conta da pessoa; o resultado é recalculado aqui.
 */
export function SavedScenarios({
  fields,
  valid,
  cdi,
  onOpen,
}: {
  fields: SimulatorFields;
  /** Os campos da tela estão sem erro: dá para guardar. */
  valid: boolean;
  cdi: string | null;
  onOpen: (fields: SimulatorFields) => void;
}) {
  const { state, reload } = useResource(api.listScenarios);
  const [name, setName] = useState("");
  const [opened, setOpened] = useState<api.SavedScenario | null>(null);
  const [deleting, setDeleting] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState("");

  const saved = state.kind === "ready" ? state.data : null;
  const rows = useMemo(
    () => (saved ?? []).map((item) => ({ item, summary: summarize(toFields(item.inputs), cdi) })),
    [saved, cdi],
  );

  async function run(action: () => Promise<unknown>, done: string) {
    setBusy(true);
    setError(null);
    setNotice("");
    try {
      await action();
      await reload();
      setNotice(done);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro inesperado.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-labelledby="cenarios-guardados" className={CARD}>
      <div className="flex flex-col gap-1">
        <h2 id="cenarios-guardados" className={CARD_TITLE}>
          Cenários guardados
        </h2>
        <p className={SUBTITLE}>Guarde o que está na tela e compare com outras ideias.</p>
      </div>
      <form
        className="flex flex-wrap items-end gap-3"
        onSubmit={(event) => {
          event.preventDefault();
          if (!valid || busy || name.trim() === "") return;
          void run(async () => {
            const { id } = await api.createScenario(name, toInputs(fields));
            setOpened({ id, name: name.trim(), inputs: toInputs(fields) });
            setName("");
          }, "Cenário guardado.");
        }}
      >
        <label className={`${LABEL} min-w-48 flex-1 sm:max-w-xs`}>
          Nome do cenário
          <input
            value={name}
            maxLength={60}
            placeholder="Ex.: aposentar aos 50"
            onChange={(event) => setName(event.target.value)}
            className={FIELD}
          />
        </label>
        <button
          type="submit"
          className={BTN_PRIMARY}
          disabled={!valid || busy || name.trim() === ""}
        >
          Guardar
        </button>
        {opened && (
          <button
            type="button"
            className={BTN_SECONDARY}
            disabled={!valid || busy}
            onClick={() =>
              void run(
                () => api.updateScenario(opened.id, opened.name, toInputs(fields)),
                `“${opened.name}” atualizado.`,
              )
            }
          >
            Atualizar “{opened.name}”
          </button>
        )}
      </form>
      <p role="status" className="text-gain text-sm empty:hidden">
        {notice}
      </p>
      {error && (
        <p role="alert" className="text-loss text-sm">
          {error}
        </p>
      )}
      {state.kind === "error" && <LoadError message={state.message} onRetry={reload} />}
      {rows.length > 0 && (
        <>
          <div
            className="relative overflow-x-auto"
            tabIndex={0}
            role="region"
            aria-label="Comparação dos cenários"
          >
            <table className="w-full min-w-[44rem] text-sm">
              <caption className="sr-only">Cenários guardados, no rendimento base</caption>
              <thead className="text-muted text-xs">
                <tr>
                  <th scope="col" className="py-2 text-left font-medium">
                    Cenário
                  </th>
                  <th scope="col" className="py-2 pl-3 text-left font-medium">
                    <span className="sr-only">Ações</span>
                  </th>
                  {[
                    "Aporte por mês",
                    "Prazo",
                    "Rendimento",
                    "No fim, em valores de hoje",
                    "Meta",
                  ].map((title) => (
                    <th key={title} scope="col" className="py-2 pl-3 text-right font-medium">
                      {title}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-line divide-y">
                {rows.map(({ item, summary }) => (
                  <tr key={item.id}>
                    <th scope="row" className="max-w-48 py-2 text-left font-medium break-words">
                      {item.name}
                    </th>
                    <td className="py-1 pl-3 text-left whitespace-nowrap">
                      <button
                        type="button"
                        className={`${BTN_LINK} min-h-11 px-2 sm:min-h-8`}
                        aria-label={`Abrir ${item.name}`}
                        onClick={() => {
                          onOpen(toFields(item.inputs));
                          setOpened(item);
                          setNotice(`“${item.name}” está na tela.`);
                          setError(null);
                        }}
                      >
                        Abrir
                      </button>
                      <button
                        type="button"
                        className={`${BTN_LINK} min-h-11 px-2 sm:min-h-8`}
                        aria-label={
                          deleting === item.id
                            ? `Confirmar: apagar ${item.name}`
                            : `Apagar ${item.name}`
                        }
                        disabled={busy}
                        onBlur={() => setDeleting(null)}
                        onClick={() => {
                          if (deleting !== item.id) {
                            setDeleting(item.id);
                            return;
                          }
                          setDeleting(null);
                          if (opened?.id === item.id) setOpened(null);
                          void run(() => api.deleteScenario(item.id), `“${item.name}” apagado.`);
                        }}
                      >
                        {deleting === item.id ? "Apagar mesmo?" : "Apagar"}
                      </button>
                    </td>
                    <Cells summary={summary} />
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="text-muted text-xs">
            Pelo rendimento base de cada um, já sem o imposto. Cenários em % do CDI usam o CDI de
            hoje.
          </p>
        </>
      )}
    </section>
  );
}

function Cells({ summary }: { summary: ScenarioSummary | null }) {
  const values = summary
    ? [
        brl(summary.monthly),
        duration(summary.years * 12),
        summary.rate,
        brl(summary.final),
        summary.reached === null
          ? "não chega"
          : summary.reached === 0
            ? "já tem"
            : `em ${duration(summary.reached)}`,
      ]
    : ["—", "—", "sem o CDI agora", "—", "—"];
  return values.map((value, index) => (
    <td key={index} className="py-2 pl-3 text-right whitespace-nowrap tabular-nums">
      {value}
    </td>
  ));
}
