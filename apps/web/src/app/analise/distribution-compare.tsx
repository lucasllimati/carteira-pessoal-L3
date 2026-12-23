"use client";

import { useState } from "react";

import { DonutChart, sliceColor } from "@/components/charts/donut-chart";
import type { CurrencyCode } from "@/lib/format";
import { formatMoney } from "@/lib/format";
import {
  MAX_COMPARE_SLICES,
  OTHER_KEY,
  compareSlices,
  formatTarget,
  gapWords,
  targetSumNote,
  unsetNote,
  type CompareRow,
  type CompareSlice,
  type Comparison,
} from "@/lib/target-compare";

const CELL = "px-3 py-2 align-top";

function colorOf(slice: CompareSlice): string {
  if (slice.unset) return "var(--mist)";
  return sliceColor(slice.colorIndex, Boolean(slice.other));
}

function percentText(value: number): string {
  return `${value.toLocaleString("pt-BR", { minimumFractionDigits: 1 })}%`;
}

/**
 * Atual × meta (a "posição ideal"): duas roscas lado a lado, hoje e meta, com as mesmas
 * cores, e uma tabela com o valor, a meta (em % e em reais) e quanto falta ou sobra. Só usa
 * as metas que a pessoa definiu em Posições → Balanceamento. A diferença vem em palavras
 * ("Falta", "Sobra"), nunca só pela cor, e respeita "ocultar valores".
 */
export function DistributionCompare({
  comparison,
  currency,
  hidden,
  subject,
  valueLabel,
  notes = [],
}: {
  comparison: Comparison;
  currency: CurrencyCode;
  hidden: boolean;
  /** "tipo" ou "ativo", para os rótulos. */
  subject: string;
  /** "Valor atual" (a mercado) ou "Total" (sem cotação, pelo custo), como na rosca normal. */
  valueLabel: string;
  /** Avisos extras de quem monta a vista (ex.: investimentos por valor ficam de fora). */
  notes?: string[];
}) {
  const [active, setActive] = useState<string | null>(null);
  const { rows, total, targetSum } = comparison;
  const slices = compareSlices(comparison);
  const foldedFrom = rows.length > MAX_COMPARE_SLICES + 1 ? MAX_COMPARE_SLICES : rows.length;
  const money = (amount: string) => formatMoney(amount, currency, hidden);
  const set = (key: string | null) => setActive(key);
  const missing = unsetNote(comparison.unset);
  const sumNote = targetSumNote(targetSum);

  return (
    <div className="mt-5 flex flex-col gap-6">
      <div className="grid items-start gap-6 @xl:grid-cols-2">
        <DonutBlock
          title="Hoje"
          totalLabel={valueLabel}
          totalText={money(total)}
          slices={slices.current}
          ariaLabel={`Hoje, por ${subject}: ${describe(slices.current)}`}
          active={active}
          onActive={set}
        />
        <DonutBlock
          title="Meta"
          totalLabel="Mesmo total"
          totalText={money(total)}
          slices={slices.target}
          ariaLabel={`Meta, por ${subject}: ${describe(slices.target)}`}
          active={active}
          onActive={set}
          empty="Nenhuma meta definida."
        />
      </div>

      <div
        role="region"
        tabIndex={0}
        aria-label={`Hoje e meta por ${subject}`}
        className="border-line focus-visible:outline-brand relative overflow-x-auto rounded-xl border focus-visible:outline-2"
      >
        <table className="w-full text-sm">
          <caption className="sr-only">
            Valor de hoje, meta e diferença por {subject}, do maior para o menor
          </caption>
          <thead className="bg-mist text-muted text-left text-xs">
            <tr>
              <th scope="col" className={CELL}>
                {subject === "ativo" ? "Ativo" : "Tipo"}
                <span className="@xl:hidden"> e hoje</span>
              </th>
              <th scope="col" className={`${CELL} hidden text-right @xl:table-cell`}>
                Hoje
              </th>
              <th scope="col" className={`${CELL} text-right`}>
                Meta
              </th>
              <th scope="col" className={`${CELL} text-right`}>
                Diferença
              </th>
            </tr>
          </thead>
          <tbody className="divide-line divide-y">
            {rows.map((row, index) => (
              <Row
                key={row.key}
                row={row}
                color={sliceColor(index, index >= foldedFrom)}
                highlighted={active === row.key || (index >= foldedFrom && active === OTHER_KEY)}
                money={money}
                onActive={set}
                folded={index >= foldedFrom}
              />
            ))}
          </tbody>
          <tfoot className="border-line border-t font-semibold">
            <tr>
              <th scope="row" className={`${CELL} text-left`}>
                Total
                <span className="block font-semibold tabular-nums @xl:hidden">{money(total)}</span>
              </th>
              <td className={`${CELL} hidden text-right tabular-nums @xl:table-cell`}>
                {money(total)}
              </td>
              <td className={`${CELL} text-right tabular-nums`}>
                {targetSum > 0 ? (
                  formatTarget(targetSum)
                ) : (
                  <>
                    —<span className="sr-only"> sem meta</span>
                  </>
                )}
              </td>
              <td className={CELL} />
            </tr>
          </tfoot>
        </table>
      </div>

      {rows.length > foldedFrom && (
        <p className="text-muted -mt-3 text-xs">
          Nas roscas, a partir da {foldedFrom + 1}ª parte tudo fica em &quot;Outros&quot; (cinza); a
          tabela mostra cada uma.
        </p>
      )}
      {[missing, sumNote, ...notes].filter(Boolean).map((text) => (
        <p key={text} className="text-muted -mt-3 text-sm">
          {text}
        </p>
      ))}
    </div>
  );
}

function describe(slices: CompareSlice[]): string {
  if (slices.length === 0) return "sem partes";
  return slices.map((s) => `${s.label} ${s.percent.toLocaleString("pt-BR")}%`).join(", ");
}

function DonutBlock({
  title,
  totalLabel,
  totalText,
  slices,
  ariaLabel,
  active,
  onActive,
  empty,
}: {
  title: string;
  totalLabel: string;
  totalText: string;
  slices: CompareSlice[];
  ariaLabel: string;
  active: string | null;
  onActive: (key: string | null) => void;
  empty?: string;
}) {
  const unset = slices.find((slice) => slice.unset);
  return (
    <figure className="m-0 flex flex-col items-center gap-2">
      <figcaption className="font-display text-base font-semibold">{title}</figcaption>
      {slices.length === 0 ? (
        <p className="text-muted py-16 text-sm">{empty ?? "Sem dados."}</p>
      ) : (
        <DonutChart
          slices={slices.map((slice) => ({
            key: slice.key,
            label: slice.label,
            percent: slice.percent,
            text: "",
            color: colorOf(slice),
          }))}
          totalLabel={totalLabel}
          totalText={totalText}
          active={active}
          onActive={onActive}
          ariaLabel={ariaLabel}
        />
      )}
      {unset && (
        <p className="text-muted text-xs">
          Sem meta: {unset.percent.toLocaleString("pt-BR")}% (parte clara da rosca).
        </p>
      )}
    </figure>
  );
}

function Row({
  row,
  color,
  highlighted,
  money,
  onActive,
  folded,
}: {
  row: CompareRow;
  color: string;
  highlighted: boolean;
  money: (amount: string) => string;
  onActive: (key: string | null) => void;
  folded: boolean;
}) {
  const words = gapWords(row.gap);
  const key = folded ? OTHER_KEY : row.key;
  return (
    <tr
      className={highlighted ? "bg-mist" : ""}
      onMouseEnter={() => onActive(key)}
      onMouseLeave={() => onActive(null)}
    >
      <th scope="row" className={`${CELL} text-left font-medium`}>
        <span className="flex items-center gap-2">
          <span
            aria-hidden="true"
            className="size-3 shrink-0 rounded-sm"
            style={{ background: color }}
          />
          <span className="min-w-0">
            {row.label}
            {row.empty && <span className="text-muted font-normal"> (sem posição)</span>}
            <span className="text-muted block text-xs font-normal tabular-nums @xl:hidden">
              {money(row.amount)} · {percentText(row.percent)}
            </span>
          </span>
        </span>
      </th>
      <td className={`${CELL} hidden text-right tabular-nums @xl:table-cell`}>
        {money(row.amount)}
        <span className="text-muted block text-xs">{percentText(row.percent)}</span>
      </td>
      <td className={`${CELL} text-right tabular-nums`}>
        {row.target === null || row.targetAmount === null ? (
          <span className="text-muted">sem meta</span>
        ) : (
          <>
            {money(row.targetAmount)}
            <span className="text-muted block text-xs">{formatTarget(row.target)}</span>
          </>
        )}
      </td>
      <td className={`${CELL} text-right tabular-nums`}>
        {words === null ? (
          <span className="text-muted">
            —<span className="sr-only"> sem diferença (sem meta)</span>
          </span>
        ) : words.kind === "na-meta" ? (
          "Na meta"
        ) : (
          <>
            {words.kind === "falta" ? "Falta " : "Sobra "}
            {money(words.amount)}
          </>
        )}
      </td>
    </tr>
  );
}
