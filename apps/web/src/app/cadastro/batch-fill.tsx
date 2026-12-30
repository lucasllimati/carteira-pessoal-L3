"use client";

import { useId, useState } from "react";

import { BTN_PRIMARY, BTN_SECONDARY, FIELD_BASE, LABEL } from "@/components/ui";
import type { AssetProfile } from "@/lib/api";
import { categoryOptions, MAX_CATEGORY } from "@/lib/asset-category";
import { count } from "@/lib/plural";
import { BATCH_FIELDS, type BatchField, batchTargets } from "@/lib/profile-batch";

/**
 * Preencher o mesmo campo em vários ativos marcados. Só monta o rascunho: quem grava é
 * "Salvar alterações", no editor, depois de conferir.
 */
export function BatchFill({
  profiles,
  selected,
  onApply,
  onClear,
}: {
  profiles: AssetProfile[];
  selected: ReadonlySet<string>;
  onApply: (targets: AssetProfile[], field: BatchField, value: string) => void;
  onClear: () => void;
}) {
  const [field, setField] = useState<BatchField>("sector");
  const [value, setValue] = useState("");
  const listId = useId();
  const targets = batchTargets(profiles, selected, field);
  const known =
    field === "region"
      ? []
      : field === "category"
        ? categoryOptions(profiles)
        : [...new Set(profiles.map((p) => p[field]).filter((v): v is string => Boolean(v)))].sort(
            (a, b) => a.localeCompare(b, "pt-BR"),
          );
  const ready = targets.length > 0 && value.trim() !== "";
  return (
    <form
      aria-label="Preencher os ativos marcados"
      onSubmit={(event) => {
        event.preventDefault();
        if (ready) onApply(targets, field, value.trim());
      }}
      className="bg-mist mt-3 flex flex-wrap items-end gap-3 rounded-xl p-3 text-sm"
    >
      <p role="status" className="w-full font-medium">
        {count(selected.size, "ativo marcado", "ativos marcados")}
        {targets.length < selected.size && (
          <span className="text-muted font-normal">
            {" "}
            · este campo vale para {targets.length} (só fundos)
          </span>
        )}
      </p>
      <label className={LABEL}>
        Campo
        <select
          value={field}
          onChange={(event) => {
            setField(event.target.value as BatchField);
            setValue("");
          }}
          className={FIELD_BASE}
        >
          {BATCH_FIELDS.filter(
            // A categoria só para quem já escreveu alguma: as classes tomaram o lugar dela.
            ({ value }) => value !== "category" || profiles.some((p) => p.category),
          ).map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      </label>
      <label className={LABEL}>
        Valor
        {field === "region" ? (
          <select
            value={value}
            onChange={(event) => setValue(event.target.value)}
            className={FIELD_BASE}
          >
            <option value="">Escolha</option>
            <option value="nacional">Nacional</option>
            <option value="internacional">Internacional</option>
            <option value="auto">Automática</option>
          </select>
        ) : (
          <>
            <input
              value={value}
              maxLength={field === "category" ? MAX_CATEGORY : 60}
              list={listId}
              onChange={(event) => setValue(event.target.value)}
              className={FIELD_BASE}
            />
            <datalist id={listId}>
              {known.map((option) => (
                <option key={option} value={option} />
              ))}
            </datalist>
          </>
        )}
      </label>
      <button type="submit" disabled={!ready} className={BTN_PRIMARY}>
        Preencher e conferir
      </button>
      <button type="button" onClick={onClear} className={BTN_SECONDARY}>
        Desmarcar
      </button>
    </form>
  );
}
