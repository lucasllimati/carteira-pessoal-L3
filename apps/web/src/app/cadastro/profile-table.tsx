"use client";

import { useId, useState } from "react";

import { ShowMore } from "@/components/show-more";
import { ROW_ACTION } from "@/components/ui";
import { shortCompany } from "@/lib/company-name";
import type { AssetClass, AssetProfile, Position } from "@/lib/api";
import type { CurrencyCode } from "@/lib/format";
import { formatMoney } from "@/lib/format";
import type { BatchField } from "@/lib/profile-batch";
import { profileRows, type TableRow, type TableSort } from "@/lib/profile-table";

import { BatchFill } from "./batch-fill";

const FIELD =
  "border-line bg-bg focus-visible:outline-brand rounded-full border px-3 py-1.5 text-sm focus-visible:outline-2";

function Cell({
  value,
  missing,
  applies = true,
  company = false,
}: {
  value: string | null;
  missing: boolean;
  applies?: boolean;
  /** Gestora ou administrador: nome curto, com a razão social ao passar o mouse. */
  company?: boolean;
}) {
  if (!applies) return <span className="text-muted">Não se aplica</span>;
  if (missing) {
    return (
      <span className="bg-warn-bg text-warn-ink rounded-full px-2 py-0.5 text-xs font-medium">
        falta
      </span>
    );
  }
  const text = value && company ? shortCompany(value) : value;
  return <span title={text === value ? undefined : (value ?? undefined)}>{text}</span>;
}

const percentText = (row: TableRow) =>
  `${row.percent.toLocaleString("pt-BR", { minimumFractionDigits: 1 })}%`;

/** Ativos à vista antes do "Mostrar mais"; "Marcar todos" vale também para o resto. */
const ROWS = 20;

/**
 * Tabela do cadastro dos ativos (plano 2026-11-28-asset-distribution), na tela Cadastro
 * dos ativos (Posições): todas as posições
 * da moeda com valor, %, classe, setor, segmento, gestora, administrador e região, o que
 * falta marcado. Filtros: a classe escolhida, busca pelo código e "Só o que
 * falta"; os acompanhados vêm junto, em cinza e sem valor; ordem alfabética, por valor ou pelo que mais falta. "Corrigir" abre o cadastro no ativo.
 */
export function ProfileTable({
  positions,
  profiles,
  loading,
  currency,
  rate = null,
  assetClass,
  hidden,
  onFix,
  onFill,
}: {
  positions: Position[];
  profiles: AssetProfile[];
  loading: boolean;
  currency: CurrencyCode;
  rate?: string | null;
  assetClass: AssetClass | null;
  hidden: boolean;
  onFix: (ticker: string) => void;
  onFill: (targets: AssetProfile[], field: BatchField, value: string) => void;
}) {
  const [search, setSearch] = useState("");
  const [onlyMissing, setOnlyMissing] = useState(false);
  const [sort, setSort] = useState<TableSort>("ativo");
  const [kind, setKind] = useState<string | null>(null);
  const [selected, setSelected] = useState<ReadonlySet<string>>(new Set());
  const [limit, setLimit] = useState(ROWS);
  const titleId = useId();
  const found = profileRows({
    positions,
    profiles,
    currency,
    rate,
    assetClass,
    search,
    onlyMissing,
    sort,
  });
  const allRows = profileRows({ positions, profiles, currency, rate, assetClass });
  const kinds = [...new Set(allRows.map((row) => row.className))].sort((a, b) =>
    a.localeCompare(b, "pt-BR"),
  );
  const rows = kind === null ? found : found.filter((row) => row.className === kind);
  // A categoria livre deu lugar às classes: só aparece para quem já escreveu alguma.
  const categorized = allRows.some((row) => row.category);
  const markAll = (on: boolean) => setSelected(new Set(on ? rows.map((r) => r.ticker) : []));
  const mark = (ticker: string, on: boolean) => {
    const next = new Set(selected);
    if (on) next.add(ticker);
    else next.delete(ticker);
    setSelected(next);
  };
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
        {kinds.length > 1 && (
          <select
            aria-label="Tipo de ativo"
            value={kind ?? ""}
            onChange={(event) => setKind(event.target.value || null)}
            className={FIELD}
          >
            <option value="">Todos os tipos</option>
            {kinds.map((name) => (
              <option key={name} value={name}>
                {name}
              </option>
            ))}
          </select>
        )}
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
            <option value="ativo">Código (A a Z)</option>
            <option value="valor">Maior valor</option>
            <option value="faltando">O que mais falta</option>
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
        <>
          <div className="mt-3 md:hidden">
            <label className="flex min-h-11 items-center gap-2.5 text-sm">
              <input
                type="checkbox"
                checked={rows.every((row) => selected.has(row.ticker))}
                onChange={(event) => markAll(event.target.checked)}
                className="accent-brand size-4"
              />
              Marcar todos os {rows.length}
            </label>
            <ul
              aria-label="Cadastro dos ativos"
              className="divide-line border-line divide-y border-t"
            >
              {rows.slice(0, limit).map((row) => (
                <ProfileCard
                  key={row.ticker}
                  row={row}
                  hidden={hidden}
                  selected={selected.has(row.ticker)}
                  onSelect={(on) => mark(row.ticker, on)}
                  onFix={onFix}
                />
              ))}
            </ul>
          </div>
          <div className="relative mt-3 hidden max-w-full overflow-x-auto md:block">
            <table className="w-full min-w-[64rem] text-left text-sm">
              <caption className="sr-only">
                Cadastro dos ativos: valor, classe, setor, segmento, gestora, administrador e região
                de cada ativo; &quot;falta&quot; marca o que precisa ser preenchido.
              </caption>
              <thead className="text-muted text-xs">
                <tr className="border-line border-b">
                  <th scope="col" className="py-2 pr-3 font-medium">
                    <label className="flex min-h-6 items-center gap-2.5">
                      <input
                        type="checkbox"
                        aria-label="Marcar todos os ativos da lista"
                        checked={rows.every((row) => selected.has(row.ticker))}
                        onChange={(event) => markAll(event.target.checked)}
                        className="accent-brand size-4"
                      />
                      Ativo
                    </label>
                  </th>
                  <th scope="col" className="py-2 pr-3 text-right font-medium whitespace-nowrap">
                    Valor aplicado (custo)
                  </th>
                  <th scope="col" className="py-2 pr-3 text-right font-medium">
                    %
                  </th>
                  {categorized && (
                    <th scope="col" className="py-2 pr-3 font-medium">
                      Categoria
                    </th>
                  )}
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
                {rows.slice(0, limit).map((row) => (
                  <tr key={row.ticker} className={`align-top ${row.watched ? "text-muted" : ""}`}>
                    <th scope="row" className="py-2 pr-3 font-semibold">
                      <label className="flex items-start gap-2.5">
                        <input
                          type="checkbox"
                          aria-label={`Marcar ${row.ticker}`}
                          checked={selected.has(row.ticker)}
                          onChange={(event) => mark(row.ticker, event.target.checked)}
                          className="accent-brand mt-0.5 size-4 shrink-0"
                        />
                        <span>
                          {row.ticker}
                          <span className="text-muted block text-xs font-normal">
                            {row.className}
                            {row.watched && <span className="block">acompanhando</span>}
                          </span>
                        </span>
                      </label>
                    </th>
                    <td className="py-2 pr-3 text-right tabular-nums">
                      {row.watched ? "—" : formatMoney(row.amount, row.currency, hidden)}
                    </td>
                    <td className="text-muted py-2 pr-3 text-right tabular-nums">
                      {row.watched ? "—" : percentText(row)}
                    </td>
                    {categorized && (
                      <td className="max-w-[12rem] py-2 pr-3">{row.category ?? "—"}</td>
                    )}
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
                        company
                      />
                    </td>
                    <td className="max-w-[12rem] py-2 pr-3">
                      <Cell
                        value={row.administrator}
                        missing={row.missing.includes("administrador")}
                        applies={row.administered}
                        company
                      />
                    </td>
                    <td className="py-2 pr-3">
                      {row.region === "nacional" ? "Nacional" : "Internacional"}
                      {row.regionAuto && (
                        <span className="text-muted block text-xs">automática</span>
                      )}
                    </td>
                    <td className="py-2 text-right">
                      <button
                        type="button"
                        onClick={() => onFix(row.ticker)}
                        aria-label={`${row.missing.length > 0 ? "Corrigir" : "Editar"} o cadastro de ${row.ticker}`}
                        className="text-brand focus-visible:outline-brand min-h-6 rounded-sm font-semibold whitespace-nowrap hover:underline focus-visible:outline-2"
                      >
                        {row.missing.length > 0 ? "Corrigir" : "Editar"}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {rows.length > limit && (
            <div className="mt-3 flex justify-center">
              <ShowMore remaining={rows.length - limit} onClick={() => setLimit(rows.length)} />
            </div>
          )}
        </>
      )}
    </section>
  );
}

/** O ativo no celular: só os campos que valem para ele, com o que falta marcado. */
function ProfileCard({
  row,
  hidden,
  selected,
  onSelect,
  onFix,
}: {
  row: TableRow;
  hidden: boolean;
  selected: boolean;
  onSelect: (on: boolean) => void;
  onFix: (ticker: string) => void;
}) {
  const pending = row.missing.length > 0;
  const fields: [string, React.ReactNode][] = [
    ["Setor", <Cell key="s" value={row.sector} missing={row.missing.includes("setor")} />],
    ["Segmento", <Cell key="g" value={row.segment} missing={row.missing.includes("segmento")} />],
  ];
  if (row.fundFields) {
    fields.push([
      "Gestora",
      <Cell key="m" company value={row.manager} missing={row.missing.includes("gestora")} />,
    ]);
  }
  if (row.administered) {
    fields.push([
      "Administrador",
      <Cell
        key="a"
        company
        value={row.administrator}
        missing={row.missing.includes("administrador")}
      />,
    ]);
  }
  if (row.category) fields.push(["Categoria", row.category]);
  fields.push(["Região", row.region === "nacional" ? "Nacional" : "Internacional"]);
  return (
    <li className={`flex flex-col gap-2 py-3 text-sm ${row.watched ? "text-muted" : ""}`}>
      <div className="flex items-start justify-between gap-3">
        <label className="flex min-h-11 items-start gap-2.5">
          <input
            type="checkbox"
            aria-label={`Marcar ${row.ticker}`}
            checked={selected}
            onChange={(event) => onSelect(event.target.checked)}
            className="accent-brand mt-0.5 size-4 shrink-0"
          />
          <span className="font-semibold">
            {row.ticker}
            <span className="text-muted block text-xs font-normal">
              {row.className}
              {row.watched && " · acompanhando"}
            </span>
          </span>
        </label>
        {!row.watched && (
          <p className="text-right tabular-nums">
            {formatMoney(row.amount, row.currency, hidden)}
            <span className="text-muted block text-xs">{percentText(row)}</span>
          </p>
        )}
      </div>
      <dl className="grid grid-cols-2 gap-x-4 gap-y-2">
        {fields.map(([label, value]) => (
          <div key={label} className="min-w-0">
            <dt className="text-muted text-xs">{label}</dt>
            <dd className="break-words">{value}</dd>
          </div>
        ))}
      </dl>
      <button
        type="button"
        onClick={() => onFix(row.ticker)}
        aria-label={`${pending ? "Corrigir" : "Editar"} o cadastro de ${row.ticker}`}
        className={`${ROW_ACTION} self-start`}
      >
        {pending ? "Corrigir" : "Editar"}
      </button>
    </li>
  );
}
