"use client";

import { useId, useState } from "react";

import { BTN_SECONDARY, FIELD, LABEL, ROW_LINK } from "@/components/ui";
import * as api from "@/lib/api";

const NEW = "new";

/** A subcategoria de uma categoria (opcional), com a criação de uma nova ali mesmo. */
export function SubcategoryField({
  category,
  value,
  options,
  onChange,
  onCreated,
  label = "Subcategoria (opcional)",
}: {
  category: string;
  value: string;
  options: api.Subcategory[];
  onChange: (id: string) => void;
  /** Relê a lista depois de criar. */
  onCreated: () => Promise<void>;
  label?: string;
}) {
  const key = useId();
  const [name, setName] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function create() {
    if (!name?.trim() || busy) return;
    setBusy(true);
    setError(null);
    try {
      const made = await api.createSubcategory(category, {
        name: name.trim(),
        nature: null,
        is_fixed: false,
      });
      await onCreated();
      onChange(made.id);
      setName(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu certo.");
    } finally {
      setBusy(false);
    }
  }

  if (name !== null)
    return (
      <div className="flex flex-col gap-1.5">
        <label htmlFor={key} className="text-sm font-medium">
          Nome da subcategoria
        </label>
        <input
          id={key}
          autoFocus
          value={name}
          maxLength={40}
          onChange={(e) => setName(e.target.value)}
          onKeyDown={(event) => {
            if (event.key !== "Enter") return;
            event.preventDefault(); // não envia o formulário de fora
            void create();
          }}
          className={FIELD}
        />
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            disabled={busy || name.trim() === ""}
            onClick={() => void create()}
            className={BTN_SECONDARY}
          >
            Criar
          </button>
          <button type="button" onClick={() => setName(null)} className={ROW_LINK}>
            Cancelar
          </button>
        </div>
        <p role="alert" className="text-loss text-sm empty:hidden">
          {error ?? ""}
        </p>
      </div>
    );
  return (
    <label className={LABEL}>
      {label}
      <select
        value={value}
        disabled={category === ""}
        onChange={(e) => (e.target.value === NEW ? setName("") : onChange(e.target.value))}
        className={`${FIELD} disabled:opacity-60`}
      >
        <option value="">{category === "" ? "Escolha a categoria antes" : "Nenhuma"}</option>
        {options
          .filter((option) => option.category_id === category)
          .map((option) => (
            <option key={option.id} value={option.id}>
              {option.name}
            </option>
          ))}
        {category !== "" && <option value={NEW}>+ Nova subcategoria</option>}
      </select>
    </label>
  );
}
