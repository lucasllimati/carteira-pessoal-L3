"use client";

import { useState } from "react";

import { FIELD_BASE, ROW_LINK, ROW_QUIET } from "@/components/ui";
import * as api from "@/lib/api";
import { type FinanceCategory, type Nature, NATURES } from "@/lib/finance";

type Run = (action: () => Promise<unknown>, text: string) => Promise<void>;
const asNature = (value: string) => (value === "" ? null : (value as Nature));

/** Dentro de uma categoria: para que ela serve e as subcategorias (criar, mudar, apagar). */
export function CategoryDetails({
  category,
  items,
  run,
}: {
  category: FinanceCategory;
  items: api.Subcategory[];
  run: Run;
}) {
  const [name, setName] = useState("");
  const expense = category.kind === "expense";
  return (
    <div className="bg-mist flex flex-col gap-4 rounded-xl p-3">
      {category.help && <p className="text-muted">{category.help}</p>}
      {expense && (
        <label className="flex flex-wrap items-center gap-2 font-medium">
          Para que serve
          <select
            value={category.nature ?? ""}
            onChange={(e) =>
              void run(
                () => api.setCategoryNature(category.id, asNature(e.target.value)),
                `${category.name}: mudou para que serve.`,
              )
            }
            className={`${FIELD_BASE} font-normal`}
          >
            <option value="">Não definido</option>
            {NATURES.map((nature) => (
              <option key={nature.value} value={nature.value}>
                {nature.label}
              </option>
            ))}
          </select>
        </label>
      )}
      {items.length > 0 && (
        <ul aria-label={`Subcategorias de ${category.name}`} className="flex flex-col gap-3">
          {items.map((item) => (
            <SubcategoryRow
              key={`${item.id}-${item.name}`}
              item={item}
              expense={expense}
              run={run}
            />
          ))}
        </ul>
      )}
      <form
        className="flex flex-wrap items-end gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          const wanted = name.trim();
          if (!wanted) return;
          void run(async () => {
            await api.createSubcategory(category.id, {
              name: wanted,
              nature: null,
              is_fixed: false,
            });
            setName("");
          }, `Subcategoria ${wanted} criada.`);
        }}
      >
        <label className="flex min-w-0 flex-1 basis-40 flex-col gap-1 font-medium">
          Nova subcategoria
          <input
            value={name}
            maxLength={40}
            onChange={(e) => setName(e.target.value)}
            className={`${FIELD_BASE} w-full font-normal`}
          />
        </label>
        <button type="submit" className={ROW_LINK}>
          Adicionar<span className="sr-only"> em {category.name}</span>
        </button>
      </form>
    </div>
  );
}

function SubcategoryRow({
  item,
  expense,
  run,
}: {
  item: api.Subcategory;
  expense: boolean;
  run: Run;
}) {
  const [name, setName] = useState(item.name);
  const save = (patch: Partial<api.SubcategoryInput>) =>
    void run(
      () =>
        api.updateSubcategory(item.id, {
          name: item.name,
          nature: item.nature,
          is_fixed: item.is_fixed,
          ...patch,
        }),
      `Subcategoria ${patch.name ?? item.name} salva.`,
    );
  return (
    <li className="flex flex-wrap items-center gap-2">
      {item.help && <p className="text-muted order-last basis-full text-xs">{item.help}</p>}
      <form
        className="flex min-w-0 flex-1 basis-48 items-center gap-1"
        onSubmit={(event) => {
          event.preventDefault();
          if (name.trim()) save({ name: name.trim() });
        }}
      >
        <input
          aria-label={`Nome da subcategoria ${item.name}`}
          value={name}
          maxLength={40}
          onChange={(e) => setName(e.target.value)}
          className={`${FIELD_BASE} w-full min-w-0`}
        />
        {name.trim() !== item.name && (
          <button type="submit" className={ROW_LINK}>
            Salvar
          </button>
        )}
      </form>
      {expense && (
        <>
          <select
            aria-label={`Para que serve ${item.name}`}
            value={item.nature ?? ""}
            onChange={(e) => save({ nature: asNature(e.target.value) })}
            className={FIELD_BASE}
          >
            <option value="">Igual à categoria</option>
            {NATURES.map((nature) => (
              <option key={nature.value} value={nature.value}>
                {nature.label}
              </option>
            ))}
          </select>
          <label className="flex min-h-11 items-center gap-2">
            <input
              type="checkbox"
              checked={item.is_fixed}
              onChange={(e) => save({ is_fixed: e.target.checked })}
              className="accent-brand size-4"
            />
            Gasto fixo<span className="sr-only">: {item.name}</span>
          </label>
        </>
      )}
      <button
        type="button"
        onClick={() =>
          void run(
            () => api.deleteSubcategory(item.id),
            `${item.name} apagada: os lançamentos continuam na categoria.`,
          )
        }
        className={ROW_QUIET}
      >
        Apagar<span className="sr-only"> {item.name}</span>
      </button>
    </li>
  );
}
