"use client";

import { useId, useState } from "react";

import type { AssetClass, AssetProfile, Position } from "@/lib/api";
import { CLASS_LABEL } from "@/lib/classes";
import type { CurrencyCode } from "@/lib/format";
import { formatMoney } from "@/lib/format";
import type { BatchField } from "@/lib/profile-batch";
import { profileRows, type TableSort } from "@/lib/profile-table";

import { BatchFill } from "./batch-fill";

const FIELD =
  "border-line bg-bg focus-visible:outline-brand rounded-full border px-3 py-1.5 text-sm focus-visible:outline-2";

function Cell({
  value,
  missing,
  applies = true,
}: {
  value: string | null;
  missing: boolean;
  applies?: boolean;
}) {
  if (!applies) return <span className="text-muted">Não se aplica</span>;
  if (missing) {
    return (
      <span className="bg-warn-bg text-warn-ink rounded-full px-2 py-0.5 text-xs font-medium">
        falta
      </span>
    );
  }
  return <span>{value}</span>;
}

/**
 * Tabela do cadastro dos ativos (plano 2026-11-28-asset-distribution), na tela Cadastro
 * dos ativos (Posições): todas as posições
 * da moeda com valor, %, classe, setor, segmento, gestora, administrador e região, o que
 * falta marcado. Filtros: a classe escolhida, busca pelo código e "Só o que
 * falta"; ordem por valor, código ou o que mais falta. "Corrigir" abre o cadastro no ativo.
 */
export function ProfileTable({
  positions,
  profiles,
  loading,
  currency,
  assetClass,
  hidden,
  onFix,
  onFill,
}: {
  positions: Position[];
  profiles: AssetProfile[];
  loading: boolean;
  currency: CurrencyCode;
  assetClass: AssetClass | null;
  hidden: boolean;
  onFix: (ticker: string) => void;
  onFill: (targets: AssetProfile[], field: BatchField, value: string) => void;
}) {
  const [search, setSearch] = useState("");
  const [onlyMissing, setOnlyMissing] = useState(false);
  const [sort, setSort] = useState<TableSort>("valor");
  const [selected, setSelected] = useState<ReadonlySet<string>>(new Set());
  const titleId = useId();
  const rows = profileRows({
    positions,
    profiles,
    currency,
    assetClass,
    search,
    onlyMissing,
    sort,
  });
  const allRows = profileRows({ positions, profiles, currency, assetClass });
  const pending = allRows.filter((row) => row.missing.length > 0).length;

  return (
    <section aria-labelledby={titleId} className="bg-surface min-w-0 rounded-2xl p-5 sm:p-6">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <h2 id={titleId} className="font-display text-lg font-semibold">
          Setor, segmento e gestora
        </h2>
        <p className="text-muted text-sm" role="status">
          {loading
            ? "Carregando…"
            : pending === 0
              ? "Tudo cadastrado."
              : `${pending} ${pending === 1 ? "ativo com campo" : "ativos com campos"} a preencher`}
        </p>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-2 text-sm">
        <label className="sr-only" htmlFor={`${titleId}-busca`}>
          Buscar ativo
        </label>
        <input
          id={`${titleId}-busca`}
          type="search"
          placeholder="Buscar código"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
          className={`${FIELD} w-40`}
        />
        <label className="flex items-center gap-2">
          <input
            type="checkbox"
            checked={onlyMissing}
            onChange={(event) => setOnlyMissing(event.target.checked)}
            className="accent-brand size-4"
          />
          Só o que falta cadastrar
        </label>
        <label className="ml-auto flex items-center gap-2">
          <span className="text-muted">Ordem</span>
          <select
            value={sort}
            onChange={(event) => setSort(event.target.value as TableSort)}
            className={FIELD}
          >
            <option value="valor">Maior valor</option>
            <option value="faltando">O que mais falta</option>
            <option value="ativo">Código</option>
          </select>
        </label>
      </div>
      {selected.size > 0 && (
        <BatchFill
          profiles={profiles}
          selected={selected}
          onApply={(targets, field, value) => {
            onFill(targets, field, value);
            setSelected(new Set());
          }}
          onClear={() => setSelected(new Set())}
        />
      )}
      {rows.length === 0 ? (
        <p className="text-muted mt-4 text-sm">
          {onlyMissing ? "Nada faltando com estes filtros." : "Nenhum ativo com estes filtros."}
        </p>
      ) : (
        <div className="relative mt-3 max-w-full overflow-x-auto">
          <table className="w-full min-w-[64rem] text-left text-sm">
            <caption className="sr-only">
              Cadastro dos ativos: valor, classe, categoria, setor, segmento, gestora, administrador
              e região de cada ativo; &quot;falta&quot; marca o que precisa ser preenchido.
            </caption>
            <thead className="text-muted text-xs">
              <tr className="border-line border-b">
                <th scope="col" className="py-2 pr-3 font-medium">
                  <label className="flex min-h-6 items-center gap-2.5">
                    <input
                      type="checkbox"
                      aria-label="Marcar todos os ativos da lista"
                      checked={rows.every((row) => selected.has(row.ticker))}
                      onChange={(event) =>
                        setSelected(new Set(event.target.checked ? rows.map((r) => r.ticker) : []))
                      }
                      className="accent-brand size-4"
                    />
                    Ativo
                  </label>
                </th>
                <th scope="col" className="py-2 pr-3 text-right font-medium">
                  Valor aplicado (custo)
                </th>
                <th scope="col" className="py-2 pr-3 text-right font-medium">
                  %
                </th>
                <th scope="col" className="py-2 pr-3 font-medium">
                  Categoria
                </th>
                <th scope="col" className="py-2 pr-3 font-medium">
                  Setor
                </th>
                <th scope="col" className="py-2 pr-3 font-medium">
                  Segmento
                </th>
                <th scope="col" className="py-2 pr-3 font-medium">
                  Gestora
                </th>
                <th scope="col" className="py-2 pr-3 font-medium">
                  Administrador
                </th>
                <th scope="col" className="py-2 pr-3 font-medium">
                  Região
                </th>
                <th scope="col" className="py-2 font-medium">
                  <span className="sr-only">Ação</span>
                </th>
              </tr>
            </thead>
            <tbody className="divide-line divide-y">
              {rows.map((row) => (
                <tr key={row.ticker} className="align-top">
                  <th scope="row" className="py-2 pr-3 font-semibold">
                    <label className="flex items-start gap-2.5">
                      <input
                        type="checkbox"
                        aria-label={`Marcar ${row.ticker}`}
                        checked={selected.has(row.ticker)}
                        onChange={(event) => {
                          const next = new Set(selected);
                          if (event.target.checked) next.add(row.ticker);
                          else next.delete(row.ticker);
                          setSelected(next);
                        }}
                        className="accent-brand mt-0.5 size-4 shrink-0"
                      />
                      <span>
                        {row.ticker}
                        <span className="text-muted block text-xs font-normal">
                          {CLASS_LABEL[row.assetClass]}
                        </span>
                      </span>
                    </label>
                  </th>
                  <td className="py-2 pr-3 text-right tabular-nums">
                    {formatMoney(row.amount, currency, hidden)}
                  </td>
                  <td className="text-muted py-2 pr-3 text-right tabular-nums">
                    {row.percent.toLocaleString("pt-BR", { minimumFractionDigits: 1 })}%
                  </td>
                  <td className="max-w-[12rem] py-2 pr-3">
                    {row.category ?? <span className="text-muted">Sem categoria</span>}
                  </td>
                  <td className="py-2 pr-3">
                    <Cell value={row.sector} missing={row.missing.includes("setor")} />
                  </td>
                  <td className="py-2 pr-3">
                    <Cell value={row.segment} missing={row.missing.includes("segmento")} />
                  </td>
                  <td className="max-w-[12rem] py-2 pr-3">
                    <Cell
                      value={row.manager}
                      missing={row.missing.includes("gestora")}
                      applies={row.fundFields}
                    />
                  </td>
                  <td className="max-w-[12rem] py-2 pr-3">
                    <Cell
                      value={row.administrator}
                      missing={row.missing.includes("administrador")}
                      applies={row.administered}
                    />
                  </td>
                  <td className="py-2 pr-3">
                    {row.region === "nacional" ? "Nacional" : "Internacional"}
                    {row.regionAuto && <span className="text-muted block text-xs">automática</span>}
                  </td>
                  <td className="py-2 text-right">
                    <button
                      type="button"
                      onClick={() => onFix(row.ticker)}
                      aria-label={`${row.missing.length > 0 ? "Corrigir" : "Editar"} o cadastro de ${row.ticker}`}
                      className="text-brand focus-visible:outline-brand rounded-sm font-semibold whitespace-nowrap hover:underline focus-visible:outline-2"
                    >
                      {row.missing.length > 0 ? "Corrigir" : "Editar"}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
