"use client";

import { MoneyInput, PercentInput } from "@/components/number-input";
import { Segmented } from "@/components/segmented";
import { BTN_SECONDARY, FIELD, LABEL, NOTICE, ROW_LINK } from "@/components/ui";
import { addDays } from "@/lib/agenda";
import type { Subcategory } from "@/lib/api";
import {
  type Draft,
  MAX_PARTS,
  MAX_PEOPLE,
  moneyText,
  type PartDraft,
  peopleShares,
  type PersonDraft,
  type SplitMode,
  sumsOf,
} from "@/lib/entry-editor";
import type { FinanceCategory } from "@/lib/finance";
import { todayIso } from "@/lib/forms";

import { SubcategoryField } from "./subcategory-field";

type Section = {
  draft: Draft;
  set: (patch: Partial<Draft>) => void;
  money: (value: string) => string;
};

/** Troca um item da lista, ou tira (`null`). */
function replaceAt<T>(items: T[], index: number, patch: Partial<T> | null): T[] {
  return items.flatMap((item, i) =>
    i !== index ? [item] : patch === null ? [] : [{ ...item, ...patch }],
  );
}

/** Uma compra em várias categorias: o que sobra fica na principal. */
export function PartsSection({
  draft,
  set,
  money,
  options,
  subcategories,
  onSubcategories,
}: Section & {
  options: FinanceCategory[];
  subcategories: Subcategory[];
  onSubcategories: () => Promise<void>;
}) {
  const sums = sumsOf(draft);
  const main = options.find((c) => c.id === draft.category_id)?.name;
  const change = (index: number, patch: Partial<PartDraft> | null) =>
    set({ parts: replaceAt(draft.parts, index, patch) });
  return (
    <>
      <p className="text-muted text-sm">
        Separe o que é de outra categoria. O resto fica em{" "}
        {main ? (
          <strong className="text-ink">{main}</strong>
        ) : (
          "uma categoria que você escolhe acima"
        )}
        .
      </p>
      {draft.parts.map((part, i) => (
        <fieldset key={i} className="border-line flex flex-col gap-3 rounded-xl border p-3">
          <legend className="sr-only">Parte {i + 1}</legend>
          <div className="grid gap-3 sm:grid-cols-3">
            <label className={LABEL}>
              Categoria da parte
              <select
                value={part.category_id}
                onChange={(e) => change(i, { category_id: e.target.value, subcategory_id: "" })}
                className={FIELD}
              >
                <option value="">Escolha</option>
                {options.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </label>
            <SubcategoryField
              label="Subcategoria da parte"
              category={part.category_id}
              value={part.subcategory_id}
              options={subcategories}
              onChange={(id) => change(i, { subcategory_id: id })}
              onCreated={onSubcategories}
            />
            <label className={LABEL}>
              Valor da parte
              <MoneyInput
                value={part.amount}
                onChange={(e) => change(i, { amount: e.target.value })}
                className={FIELD}
              />
            </label>
          </div>
          <button
            type="button"
            onClick={() => change(i, null)}
            className={`${ROW_LINK} -ml-3 self-start`}
          >
            Tirar a parte {i + 1}
          </button>
        </fieldset>
      ))}
      {draft.parts.length > 0 && sums && (
        <p role="status" className={NOTICE}>
          {sums.rest.startsWith("-") || sums.rest === "0.00"
            ? "As partes precisam somar menos que o lançamento."
            : `${money(sums.parts)} em outras categorias; ${money(sums.rest)} ${main ? `em ${main}` : "na categoria principal"}.`}
        </p>
      )}
      {draft.parts.length < MAX_PARTS && (
        <button
          type="button"
          onClick={() =>
            set({ parts: [...draft.parts, { category_id: "", subcategory_id: "", amount: "" }] })
          }
          className={`${BTN_SECONDARY} self-start`}
        >
          {draft.parts.length === 0 ? "Separar uma parte" : "Separar outra parte"}
        </button>
      )}
    </>
  );
}

const newPerson = (): PersonDraft => ({
  who: "",
  value: "",
  remind_on: addDays(todayIso(), 7),
  note: null,
});

/** Quem deve uma parte deste gasto, quanto e quando cobrar. */
export function PeopleSection({
  draft,
  set,
  money,
  unnamed,
}: Section & {
  /** Já dividido sem dizer com quem: a parte da pessoa. */
  unnamed: string | null;
}) {
  const shares = peopleShares(draft);
  const sums = sumsOf(draft);
  const change = (index: number, patch: Partial<PersonDraft> | null) =>
    set({ people: replaceAt(draft.people, index, patch) });
  /** Ao trocar para "Valor", começa do que já estava dividido. */
  const mode = (split: SplitMode) =>
    set({
      split,
      people: draft.people.map((person, i) => ({
        ...person,
        value: split === "value" ? moneyText(shares[i] ?? "") : "",
      })),
    });
  return (
    <>
      {unnamed !== null && draft.people.length === 0 && (
        <p className={NOTICE}>
          Já está dividido: {money(unnamed)} são seus, sem dizer quem deve o resto. Ao pôr as
          pessoas aqui, vale a divisão nova.
        </p>
      )}
      {draft.people.length > 0 && (
        <>
          <Segmented
            label="Como dividir"
            value={draft.split}
            onChange={mode}
            options={[
              { value: "equal", label: "Partes iguais" },
              { value: "value", label: "Por valor" },
              { value: "percent", label: "Por %" },
            ]}
          />
          {draft.split === "equal" && (
            <label className="flex min-h-11 items-center gap-3 text-sm">
              <input
                type="checkbox"
                checked={draft.withMe}
                onChange={(e) => set({ withMe: e.target.checked })}
                className="accent-brand size-4 shrink-0"
              />
              Eu também pago uma parte
            </label>
          )}
        </>
      )}
      {draft.people.map((person, i) => (
        <fieldset key={i} className="border-line flex flex-col gap-3 rounded-xl border p-3">
          <legend className="sr-only">Pessoa {i + 1}</legend>
          <div className="grid gap-3 sm:grid-cols-3">
            <label className={LABEL}>
              Quem deve
              <input
                value={person.who}
                maxLength={60}
                autoComplete="off"
                onChange={(e) => change(i, { who: e.target.value })}
                className={FIELD}
              />
            </label>
            {draft.split === "equal" ? (
              <p className={LABEL}>
                Quanto deve
                <span className="py-2.5 font-semibold tabular-nums">
                  {shares[i] === null ? "Falta o valor" : money(shares[i])}
                </span>
              </p>
            ) : (
              <label className={LABEL}>
                {draft.split === "value" ? "Quanto deve" : "Quantos %"}
                {draft.split === "value" ? (
                  <MoneyInput
                    value={person.value}
                    onChange={(e) => change(i, { value: e.target.value })}
                    className={FIELD}
                  />
                ) : (
                  <PercentInput
                    value={person.value}
                    onChange={(e) => change(i, { value: e.target.value })}
                    className={FIELD}
                  />
                )}
              </label>
            )}
            <label className={LABEL}>
              Cobrar em
              <input
                type="date"
                value={person.remind_on}
                onChange={(e) => change(i, { remind_on: e.target.value })}
                className={FIELD}
              />
            </label>
          </div>
          <button
            type="button"
            onClick={() => change(i, null)}
            className={`${ROW_LINK} -ml-3 self-start`}
          >
            Tirar {person.who.trim() || `a pessoa ${i + 1}`}
          </button>
        </fieldset>
      ))}
      {draft.people.length > 0 && sums && (
        <p role="status" className={NOTICE}>
          {sums.own.startsWith("-")
            ? "As pessoas e as devoluções somam mais que o gasto."
            : `Te devem ${money(sums.people)}. ${sums.own === "0.00" ? "Nada deste gasto é seu" : `São seus ${money(sums.own)}`}.`}
        </p>
      )}
      {draft.people.length < MAX_PEOPLE && (
        <button
          type="button"
          onClick={() => set({ people: [...draft.people, newPerson()] })}
          className={`${BTN_SECONDARY} self-start`}
        >
          {draft.people.length === 0 ? "Pôr uma pessoa" : "Pôr outra pessoa"}
        </button>
      )}
    </>
  );
}
