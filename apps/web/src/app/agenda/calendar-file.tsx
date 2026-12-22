"use client";

import { useState } from "react";

import { PRIMARY } from "@/components/trade-form";
import type { AgendaItem, AgendaKind } from "@/lib/agenda";
import { AGENDA_KIND_LABEL, toIcs } from "@/lib/agenda";
import { formatMoney } from "@/lib/format";
import { CARD } from "@/components/ui";

const KINDS = Object.keys(AGENDA_KIND_LABEL) as AgendaKind[];

function download(text: string) {
  const url = URL.createObjectURL(new Blob([text], { type: "text/calendar;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = "agenda-carteira.ics";
  link.click();
  URL.revokeObjectURL(url);
}

/** O arquivo de calendário: a pessoa escolhe o que vai e se os valores vão junto. */
export function CalendarFile({ items }: { items: AgendaItem[] }) {
  const [kinds, setKinds] = useState<ReadonlySet<AgendaKind>>(
    new Set(["darf", "invoice", "maturity"]),
  );
  const [withValues, setWithValues] = useState(false);
  const chosen = items.filter((item) => kinds.has(item.kind));

  const toggle = (kind: AgendaKind) =>
    setKinds((current) => {
      const next = new Set(current);
      if (!next.delete(kind)) next.add(kind);
      return next;
    });

  return (
    <section aria-labelledby="agenda-arquivo" className={CARD}>
      <div>
        <h2 id="agenda-arquivo" className="font-display text-lg font-semibold">
          Levar para o calendário
        </h2>
        <p className="text-muted max-w-prose text-sm">
          Baixe um arquivo e abra no calendário do celular ou do computador: DARF, fatura,
          vencimento e recorrente que sai avisam na véspera. O app não envia nada; se o seu
          calendário sincroniza com a nuvem, o conteúdo do arquivo vai junto.
        </p>
      </div>
      <fieldset className="flex flex-wrap gap-4 text-sm">
        <legend className="sr-only">O que vai no arquivo</legend>
        {KINDS.map((kind) => (
          <label key={kind} className="flex items-center gap-2 py-1">
            <input
              type="checkbox"
              checked={kinds.has(kind)}
              onChange={() => toggle(kind)}
              className="accent-brand size-4"
            />
            {AGENDA_KIND_LABEL[kind]}
          </label>
        ))}
      </fieldset>
      <label className="flex items-center gap-2 text-sm">
        <input
          type="checkbox"
          checked={withValues}
          onChange={(event) => setWithValues(event.target.checked)}
          className="accent-brand size-4"
        />
        Incluir os valores no arquivo
      </label>
      <button
        type="button"
        disabled={chosen.length === 0}
        onClick={() =>
          download(
            toIcs(chosen, {
              stamp: new Date().toISOString(),
              withValues,
              format: (amount, currency) => formatMoney(amount, currency),
            }),
          )
        }
        className={`${PRIMARY} self-start disabled:opacity-60`}
      >
        Baixar {chosen.length} {chosen.length === 1 ? "compromisso" : "compromissos"}
      </button>
    </section>
  );
}
