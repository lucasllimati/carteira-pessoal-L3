"use client";

import { type ReactNode, useState } from "react";

import { FIELD, LABEL, ROW_LINK } from "@/components/ui";
import type { FinanceTransaction, SourceGroup } from "@/lib/api";
import { entryOf } from "@/lib/entry-name";
import { formatDate } from "@/lib/format";
import { mainSources } from "@/lib/funding";

const LABELS: Record<SourceGroup["kind"], string> = {
  main: "Renda principal (salário e pró-labore)",
  profit: "Lucros da empresa",
  taken: "Resgates",
  other: "Outras entradas",
  yield: "Rendimentos (em geral, reinvestidos)",
};

/** As opções de "foi pago com", separadas pelo tipo do dinheiro. */
function SourceOptions({
  options,
  groups,
  money,
}: {
  options: FinanceTransaction[];
  groups: SourceGroup[];
  money: (value: string) => string;
}) {
  return groups.map(({ kind, ids }) => (
    <optgroup key={kind} label={LABELS[kind]}>
      {options
        .filter((item) => ids.includes(item.id))
        .map((item) => (
          <option key={item.id} value={item.id}>
            {formatDate(item.posted_on)} · {entryOf(item).name} · {money(item.amount)}
          </option>
        ))}
    </optgroup>
  ));
}

/** O campo de que dinheiro pagou: abre com as principais e mostra todas quando a pessoa pede. */
export function SourceSelect({
  label,
  value,
  busy,
  options,
  groups,
  using,
  money,
  onChoose,
  children,
}: {
  label: string;
  value: string;
  busy: boolean;
  options: FinanceTransaction[];
  groups: SourceGroup[];
  /** O que já paga hoje: nunca some da lista. */
  using: (string | null)[];
  money: (value: string) => string;
  onChoose: (income: string) => Promise<void>;
  /** Uma opção a mais, antes do automático. */
  children?: ReactNode;
}) {
  const [all, setAll] = useState(false);
  const short = mainSources(options, groups, new Set([value, ...using]));
  const size = (list: SourceGroup[]) => list.reduce((sum, { ids }) => sum + ids.length, 0);
  const total = size(groups);
  return (
    <div>
      <label className={LABEL}>
        {label}
        <select
          value={value}
          disabled={busy}
          onChange={(e) => void onChoose(e.target.value)}
          className={FIELD}
        >
          {children}
          <option value="">Automático</option>
          <SourceOptions options={options} groups={all ? groups : short} money={money} />
        </select>
      </label>
      {size(short) < total && (
        <button type="button" onClick={() => setAll(!all)} className={ROW_LINK}>
          {all ? "Mostrar só as principais" : `Mostrar todas as ${total} entradas na lista`}
        </button>
      )}
    </div>
  );
}
