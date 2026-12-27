"use client";

import { useState } from "react";

import { AssetLink } from "@/components/asset-link";
import { Pulse } from "@/components/card";
import type { Position } from "@/lib/api";

/**
 * Ativos lado a lado: tabela que ordena pela coluna no computador e cartões no celular. A
 * primeira coluna é o código e a segunda, o valor, que começa na frente (do maior ao menor).
 */
export function SideBySide<T extends { position: Position }, K extends string>({
  label,
  labelledBy,
  columns,
  rows,
  cell,
  order,
}: {
  /** "Seus FIIs". */
  label: string;
  labelledBy: string;
  columns: readonly { key: K; label: string; hint?: string }[];
  rows: T[];
  /** O texto da célula; "—" sem o dado. */
  cell: (row: T, key: K) => string;
  order: (rows: T[], key: K, descending: boolean) => T[];
}) {
  const [sort, setSort] = useState({ key: columns[1].key, descending: true });
  const sorted = order(rows, sort.key, sort.descending);
  const pick = (key: K) =>
    setSort({ key, descending: sort.key === key ? !sort.descending : key !== columns[0].key });
  return (
    <>
      <div className="flex flex-col gap-3 md:hidden">
        <label className="text-muted flex items-center gap-2 text-sm">
          Ordenar por
          <select
            value={sort.key}
            onChange={(event) => pick(event.target.value as K)}
            className="border-line bg-bg text-ink focus-visible:outline-brand min-h-11 min-w-0 rounded-full border px-3 text-sm focus-visible:outline-2"
          >
            {columns.map((column) => (
              <option key={column.key} value={column.key}>
                {column.label}
              </option>
            ))}
          </select>
        </label>
        <ul aria-label={label} className="divide-line divide-y">
          {sorted.map((row) => (
            <li key={row.position.ticker} className="flex flex-col gap-2 py-4">
              <div className="flex justify-between gap-3 font-semibold">
                <AssetLink ticker={row.position.ticker} />
                <span className="tabular-nums">{cell(row, columns[1].key)}</span>
              </div>
              <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
                {columns.slice(2).map((column) => (
                  <div key={column.key}>
                    <dt className="text-muted text-xs">{column.label}</dt>
                    <dd className="tabular-nums">{cell(row, column.key)}</dd>
                  </div>
                ))}
              </dl>
            </li>
          ))}
        </ul>
      </div>
      <div
        role="region"
        aria-label={`${label} lado a lado (role para os lados)`}
        tabIndex={0}
        className="focus-visible:outline-brand relative hidden overflow-x-auto rounded-lg focus-visible:outline-2 md:block"
      >
        <table aria-labelledby={labelledBy} className="w-full text-sm">
          <thead className="text-muted border-line border-b">
            <tr>
              {columns.map((column) => (
                <th
                  key={column.key}
                  scope="col"
                  aria-sort={
                    sort.key !== column.key
                      ? undefined
                      : sort.descending
                        ? "descending"
                        : "ascending"
                  }
                  className={`px-2 py-2 font-medium first:pl-0 last:pr-0 ${column.key === columns[0].key ? "text-left" : "text-right"}`}
                >
                  <button
                    type="button"
                    title={column.hint}
                    onClick={() => pick(column.key)}
                    className={`focus-visible:outline-brand hover:text-ink min-h-6 rounded-sm focus-visible:outline-2 ${sort.key === column.key ? "text-ink font-semibold" : ""}`}
                  >
                    {column.label}
                    <span aria-hidden="true">
                      {sort.key !== column.key ? "" : sort.descending ? " ↓" : " ↑"}
                    </span>
                  </button>
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-line divide-y">
            {sorted.map((row) => (
              <tr key={row.position.ticker}>
                <th scope="row" className="py-3 pr-2 text-left font-semibold">
                  <AssetLink ticker={row.position.ticker} />
                </th>
                {columns.slice(1).map((column) => (
                  <td
                    key={column.key}
                    className="px-2 py-3 text-right whitespace-nowrap tabular-nums last:pr-0"
                  >
                    {cell(row, column.key)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

/** O lugar da tabela enquanto ela carrega, já do tamanho certo: o que vem embaixo não pula. */
export function SideBySidePulse({
  label,
  rows,
  columns,
}: {
  label: string;
  rows: number;
  columns: number;
}) {
  const lines = Math.ceil((columns - 2) / 2);
  // No celular, um cartão por ativo; no computador, o cabeçalho e uma linha por ativo.
  const size = {
    "--phone": `${56 + rows * (57 + lines * 44)}px`,
    "--wide": `${41 + rows * 45}px`,
  } as React.CSSProperties;
  return (
    <div style={size}>
      <Pulse label={label} className="bg-mist h-(--phone) rounded-xl md:h-(--wide)" />
    </div>
  );
}
