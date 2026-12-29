"use client";

import { useState } from "react";

import { BTN_PRIMARY, BTN_SECONDARY, ROW_LINK } from "@/components/ui";
import {
  type Choice,
  type ColumnId,
  defaultColumns,
  labelOf,
  LOCKED,
  moveColumn,
} from "@/lib/entry-columns";

/** Quais colunas aparecem e em que ordem: arrastar ou usar as setas. */
export function ColumnPicker({
  columns,
  onChange,
  onClose,
}: {
  columns: Choice[];
  onChange: (columns: Choice[]) => void;
  onClose: () => void;
}) {
  const [dragged, setDragged] = useState<ColumnId | null>(null);
  const [moved, setMoved] = useState("");
  const step = (index: number, by: -1 | 1) => {
    const { id } = columns[index];
    onChange(moveColumn(columns, id, columns[index + by].id));
    setMoved(`${labelOf(id)}: posição ${index + by + 1} de ${columns.length}.`);
  };
  const setAll = (on: boolean) =>
    onChange(columns.map((c) => ({ ...c, on: on || c.id === LOCKED })));
  return (
    <div className="flex flex-col gap-4">
      <p className="text-muted text-sm">
        Marque o que quer ver. Arraste ou use as setas para mudar a ordem. A escolha fica neste
        navegador.
      </p>
      <div className="flex flex-wrap gap-x-2">
        <button type="button" onClick={() => setAll(true)} className={ROW_LINK}>
          Mostrar todas
        </button>
        <button type="button" onClick={() => setAll(false)} className={ROW_LINK}>
          Só a descrição
        </button>
      </div>
      <ul className="divide-line divide-y">
        {columns.map(({ id, on }, index) => (
          <li
            key={id}
            draggable
            onDragStart={(event) => {
              event.dataTransfer.effectAllowed = "move";
              event.dataTransfer.setData("text/plain", id);
              setDragged(id);
            }}
            onDragOver={(event) => {
              if (dragged) event.preventDefault();
            }}
            onDrop={(event) => {
              event.preventDefault();
              if (dragged) onChange(moveColumn(columns, dragged, id));
              setDragged(null);
            }}
            onDragEnd={() => setDragged(null)}
            className={`flex cursor-grab items-center gap-3 py-1 text-sm ${dragged === id ? "opacity-50" : ""}`}
          >
            <span aria-hidden="true" className="text-muted select-none">
              ⠿
            </span>
            <label className="flex min-h-11 min-w-0 flex-1 cursor-pointer items-center gap-3 sm:min-h-9">
              <input
                type="checkbox"
                checked={on}
                disabled={id === LOCKED}
                onChange={(event) =>
                  onChange(
                    columns.map((c) => (c.id === id ? { ...c, on: event.target.checked } : c)),
                  )
                }
                className="accent-brand size-4 shrink-0"
              />
              <span className="min-w-0">{labelOf(id)}</span>
              {id === LOCKED && <span className="text-muted text-xs">sempre aparece</span>}
            </label>
            {([-1, 1] as const).map((by) => (
              <button
                key={by}
                type="button"
                disabled={columns[index + by] === undefined}
                onClick={() => step(index, by)}
                className={ROW_LINK}
              >
                <span aria-hidden="true">{by === -1 ? "↑" : "↓"}</span>
                <span className="sr-only">
                  {by === -1 ? "Subir" : "Descer"} {labelOf(id)}
                </span>
              </button>
            ))}
          </li>
        ))}
      </ul>
      <p role="status" className="sr-only">
        {moved}
      </p>
      <div className="bg-surface sticky bottom-0 flex flex-wrap gap-3 py-2">
        <button type="button" onClick={onClose} className={BTN_PRIMARY}>
          Pronto
        </button>
        <button type="button" onClick={() => onChange(defaultColumns())} className={BTN_SECONDARY}>
          Voltar ao padrão
        </button>
      </div>
    </div>
  );
}
