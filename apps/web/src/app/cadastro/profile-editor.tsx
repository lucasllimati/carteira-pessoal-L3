"use client";

import { useId, useRef, useState } from "react";

import { LoadError } from "@/components/load-error";
import { usePortfolio } from "@/components/portfolio-provider";
import type { Resource } from "@/components/use-resource";
import * as api from "@/lib/api";
import type { AssetProfile } from "@/lib/api";
import { CLASS_LABEL } from "@/lib/classes";
import { categoryOptions, MAX_CATEGORY, sameCategory } from "@/lib/asset-category";
import { fieldApplies } from "@/lib/distribution";
import { missingFields } from "@/lib/profile-table";
import { parseProfilesCsv, profilesCsv } from "@/lib/profile-csv";
import { count } from "@/lib/plural";
import { formatCnpj } from "@/lib/cnpj";

import { AssetGroups } from "./asset-groups";
import { TickerAliases } from "./ticker-aliases";
import { BTN_PRIMARY, BTN_SECONDARY } from "@/components/ui";
import { EmptyState } from "@/components/card";

const FIELD =
  "border-line bg-bg focus-visible:outline-brand w-full min-w-0 rounded-xl border px-2.5 py-1.5 text-sm focus-visible:outline-2";

/** Classificação usual de FIIs (sugestões no campo; a pessoa escreve o que quiser). */
const FII_SECTORS = ["Tijolo", "Papel", "Híbrido", "Fundo de Fundos", "Desenvolvimento"];
const FII_SEGMENTS = [
  "Logística",
  "Shopping",
  "Lajes corporativas",
  "Renda urbana",
  "Recebíveis",
  "Híbrido",
  "Residencial",
  "Hospitalar",
  "Agro",
];

export type RegionChoice = "auto" | "nacional" | "internacional";
export type Draft = {
  /** Nome livre da pessoa: só agrupa a distribuição. */
  category: string;
  sector: string;
  segment: string;
  manager: string;
  administrator: string;
  cnpj: string;
  legal_name: string;
  region: RegionChoice;
};
export type Drafts = Record<string, Draft>;

const TEXT_FIELDS = [
  ["category", "Categoria (sua)", "categoria", MAX_CATEGORY],
  ["sector", "Setor", "setor", 60],
  ["segment", "Segmento", "segmento", 60],
  ["manager", "Gestora", "gestora", 80],
  ["administrator", "Administrador", "administrador", 80],
  ["cnpj", "CNPJ", null, 18],
  ["legal_name", "Razão social", null, 120],
] as const;

export function savedDraft(item: AssetProfile): Draft {
  return {
    category: item.category ?? "",
    sector: item.sector ?? "",
    segment: item.segment ?? "",
    manager: item.manager ?? "",
    administrator: item.administrator ?? "",
    cnpj: item.cnpj ? formatCnpj(item.cnpj) : "",
    legal_name: item.legal_name ?? "",
    region: item.region_auto ? "auto" : item.region,
  };
}

/** O que vai para a API: campo vazio apaga; região "auto" volta para a regra automática. */
export function draftInput(draft: Draft): api.AssetProfileInput {
  return {
    category: draft.category.trim() || null,
    sector: draft.sector.trim() || null,
    segment: draft.segment.trim() || null,
    manager: draft.manager.trim() || null,
    administrator: draft.administrator.trim() || null,
    cnpj: draft.cnpj.trim() || null,
    legal_name: draft.legal_name.trim() || null,
    region: draft.region === "auto" ? null : draft.region,
  };
}

/** CNPJ igual com outra pontuação ou em minúsculas não é mudança (a API guarda só as 14 posições). */
const comparable = (key: keyof Draft, value: string) =>
  key === "cnpj" ? value.replace(/[\s./-]/g, "").toUpperCase() : value.trim();

const sameDraft = (a: Draft, b: Draft) =>
  (Object.keys(a) as (keyof Draft)[]).every(
    (key) => comparable(key, a[key]) === comparable(key, b[key]),
  );

/** Rascunhos que mudam algo em relação ao salvo (os iguais não contam). */
export function pendingDrafts(items: AssetProfile[], drafts: Drafts): [AssetProfile, Draft][] {
  return items.flatMap((item) => {
    const draft = drafts[item.ticker];
    return draft && !sameDraft(draft, savedDraft(item)) ? [[item, draft]] : [];
  });
}

export function suggestionMessage(result: api.ProfileSuggestion): string {
  const sectors = result.filled + result.companies_filled + result.known_filled;
  const parts: string[] = [];
  if (sectors > 0) parts.push(`${count(sectors, "ativo")} com cadastro completado.`);
  if (result.funds_filled > 0) {
    parts.push(`${count(result.funds_filled, "fundo")} com dados da CVM.`);
  }
  if (parts.length === 0) parts.push("Nada novo para preencher.");
  const failed = [...result.failed, ...result.funds_failed];
  if (failed.length > 0) parts.push(`Sem resposta para ${failed.join(", ")} agora.`);
  return parts.join(" ");
}

type Field = (typeof TEXT_FIELDS)[number][0];

/** Gestora e administrador só onde valem; o que já foi escrito continua editável. */
function editable(item: AssetProfile, field: Field, value: string): boolean {
  if (field === "manager" || field === "administrator") {
    return fieldApplies(item.asset_class, field) || value !== "";
  }
  return true;
}

/**
 * Cadastro dos ativos (ADR 0012). Edita setor, segmento, gestora, administrador e região
 * de cada ativo aberto; as mudanças ficam num rascunho (mantido ao fechar) até "Salvar
 * alterações", que grava tudo de uma vez (tudo ou nada). "Preencher automaticamente" usa a
 * lista fixa (FIIs, Fiagros, ETFs, cripto), a CVM (gestora e administrador dos fundos), a
 * B3 (setor das ações) e o Yahoo (BDRs, stocks, REITs), só no que está vazio, e diz o que
 * ainda falta. A planilha (CSV) baixa e importa o cadastro inteiro.
 */
export function ProfileEditor({
  state,
  reload,
  drafts,
  setDrafts,
  focus = null,
  filling = false,
}: {
  state: Resource<AssetProfile[]>;
  reload: () => Promise<void>;
  drafts: Drafts;
  setDrafts: (next: Drafts) => void;
  /** Abriu pelo "Corrigir" de um ativo: a lista começa filtrada nele. */
  focus?: string | null;
  /** O preenchimento automático da abertura ainda está rodando. */
  filling?: boolean;
}) {
  const { retry } = usePortfolio();
  const [search, setSearch] = useState(focus ?? "");
  const [onlyMissing, setOnlyMissing] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState<"suggest" | "save" | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const listId = useId();

  if (state.kind === "loading") {
    return <p className="text-muted text-sm">Carregando o cadastro…</p>;
  }
  if (state.kind === "error") {
    return <LoadError message={state.message} onRetry={reload} />;
  }
  const items = state.data;
  const pending = pendingDrafts(items, drafts);
  const query = search.trim().toUpperCase();
  const visible = items.filter((item) => {
    if (query && !item.ticker.includes(query)) return false;
    return !onlyMissing || missingFields(item.asset_class, item).length > 0;
  });
  const left = items.filter((item) => missingFields(item.asset_class, item).length > 0);
  const known = (pick: (item: AssetProfile) => string | null, extra: string[] = []) =>
    [...new Set([...extra, ...items.map(pick).filter((v): v is string => Boolean(v))])].sort(
      (a, b) => a.localeCompare(b, "pt-BR"),
    );

  const failed = async (error: unknown, fallback: string) => {
    if (error instanceof api.UnauthorizedError) {
      await retry(); // sessão expirada: a moldura leva ao login
      return;
    }
    setMessage({ ok: false, text: error instanceof Error ? error.message : fallback });
  };

  const suggest = async () => {
    setBusy("suggest");
    setMessage(null);
    try {
      const result = await api.suggestAssetProfiles("todas");
      setMessage({ ok: true, text: suggestionMessage(result) });
      await reload();
    } catch (error) {
      await failed(error, "Não foi possível buscar agora.");
    } finally {
      setBusy(null);
    }
  };

  const save = async () => {
    setBusy("save");
    setMessage(null);
    const editing = new Set(pending.map(([item]) => item.ticker));
    const others = items.filter((item) => !editing.has(item.ticker));
    try {
      await api.saveAssetProfiles(
        pending.map(([item, draft]) => ({
          ticker: item.ticker,
          ...draftInput({ ...draft, category: sameCategory(draft.category, others) }),
        })),
      );
      setDrafts({});
      setMessage({
        ok: true,
        text: pending.length === 1 ? "1 ativo salvo." : `${pending.length} ativos salvos.`,
      });
      await reload();
    } catch (error) {
      await failed(error, "Não foi possível salvar. Suas alterações continuam aqui.");
    } finally {
      setBusy(null);
    }
  };

  const download = () => {
    const merged = items.map((item) => {
      const draft = drafts[item.ticker];
      if (!draft) return item;
      return {
        ...item,
        category: draft.category || null,
        sector: draft.sector || null,
        segment: draft.segment || null,
        manager: draft.manager || null,
        administrator: draft.administrator || null,
        cnpj: draft.cnpj || null,
        legal_name: draft.legal_name || null,
        region: draft.region === "auto" ? item.region : draft.region,
        region_auto: draft.region === "auto",
      };
    });
    const blob = new Blob([`﻿${profilesCsv(merged)}`], { type: "text/csv;charset=utf-8" });
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = "cadastro-dos-ativos.csv";
    link.click();
    URL.revokeObjectURL(link.href);
  };

  const importFile = async (file: File) => {
    setMessage(null);
    if (file.size > 512_000) {
      setMessage({ ok: false, text: "A planilha precisa ter até 500 KB." });
      return;
    }
    const parsed = parseProfilesCsv(await file.text());
    if (parsed.errors.length > 0) {
      setMessage({ ok: false, text: parsed.errors.slice(0, 5).join(" ") });
      return;
    }
    const byTicker = new Map(items.map((item) => [item.ticker, item]));
    const next: Drafts = { ...drafts };
    const unknown: string[] = [];
    for (const row of parsed.items) {
      const item = byTicker.get(row.ticker);
      if (!item) {
        unknown.push(row.ticker);
        continue;
      }
      const base = next[row.ticker] ?? savedDraft(item);
      next[row.ticker] = {
        category: row.category === undefined ? base.category : (row.category ?? ""),
        sector: row.sector === undefined ? base.sector : (row.sector ?? ""),
        segment: row.segment === undefined ? base.segment : (row.segment ?? ""),
        manager: row.manager === undefined ? base.manager : (row.manager ?? ""),
        administrator:
          row.administrator === undefined ? base.administrator : (row.administrator ?? ""),
        cnpj: row.cnpj === undefined ? base.cnpj : (row.cnpj ?? ""),
        legal_name: row.legal_name === undefined ? base.legal_name : (row.legal_name ?? ""),
        region: row.region === undefined ? base.region : (row.region ?? "auto"),
      };
    }
    setDrafts(next);
    const changed = pendingDrafts(items, next).length;
    setMessage({
      ok: true,
      text:
        `Planilha lida: ${count(changed, "ativo")} com mudanças, ainda não salvas. Confira e clique em ` +
        `"Salvar alterações".` +
        (unknown.length > 0 ? ` Fora desta carteira: ${unknown.join(", ")}.` : ""),
    });
  };

  return (
    <div className="flex flex-col gap-4">
      <p className="text-muted text-sm">
        &quot;Preencher automaticamente&quot; completa só o que está vazio: FIIs, Fiagros, ETFs e
        cripto por uma lista do próprio app, gestora e administrador dos fundos pelos dados abertos
        da CVM (nada sai daqui), e o setor das ações, BDRs, stocks e REITs pela B3 e pelo Yahoo (só
        os códigos saem). Com as cotações ligadas, isso roda sozinho ao abrir. O que você escreveu
        nunca é trocado, e as mudanças ficam guardadas aqui até &quot;Salvar alterações&quot;.
      </p>
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={() => void save()}
          disabled={pending.length === 0 || busy !== null}
          className={BTN_PRIMARY}
        >
          {busy === "save"
            ? "Salvando…"
            : pending.length === 0
              ? "Nada para salvar"
              : `Salvar alterações (${pending.length})`}
        </button>
        <button
          type="button"
          onClick={() => void suggest()}
          disabled={busy !== null || filling}
          className={BTN_SECONDARY}
        >
          {busy === "suggest" || filling ? "Preenchendo…" : "Preencher automaticamente"}
        </button>
        <button type="button" onClick={download} className={BTN_SECONDARY}>
          Baixar planilha
        </button>
        <button type="button" onClick={() => fileRef.current?.click()} className={BTN_SECONDARY}>
          Importar planilha
        </button>
        <input
          ref={fileRef}
          type="file"
          accept=".csv,text/csv"
          className="sr-only"
          tabIndex={-1}
          aria-hidden="true"
          onChange={(event) => {
            const file = event.target.files?.[0];
            event.target.value = "";
            if (file) void importFile(file);
          }}
        />
        {pending.length > 0 && (
          <button
            type="button"
            onClick={() => setDrafts({})}
            className="text-muted hover:text-ink focus-visible:outline-brand rounded-sm text-sm underline-offset-2 hover:underline focus-visible:outline-2"
          >
            Descartar alterações
          </button>
        )}
      </div>
      <p
        role="status"
        className={`text-sm empty:hidden ${message?.ok === false ? "text-loss" : "text-ink"}`}
      >
        {message?.text ?? ""}
      </p>
      {left.length > 0 && !filling && busy === null && (
        <p className="text-muted text-sm">
          {left.length === 1 ? "Falta completar à mão: " : "Faltam completar à mão: "}
          {left.map((item) => item.ticker).join(", ")}.{" "}
          {left.length === 1
            ? "Nenhuma fonte tem esse ativo: escreva nos campos abaixo."
            : "Nenhuma fonte tem esses ativos: escreva nos campos abaixo."}
        </p>
      )}
      <div className="flex flex-wrap items-center gap-3 text-sm">
        <input
          type="search"
          aria-label="Buscar ativo no cadastro"
          placeholder="Buscar código"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
          className="border-line bg-bg focus-visible:outline-brand w-40 rounded-full border px-3 py-1.5 focus-visible:outline-2"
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
        {(query || onlyMissing) && (
          <span className="text-muted">
            {visible.length} de {count(items.length, "ativo")}
          </span>
        )}
      </div>
      {items.length === 0 ? (
        <EmptyState action={{ label: "Lançar uma compra", href: "/lancamentos" }}>
          Nenhum ativo aberto nesta carteira.
        </EmptyState>
      ) : visible.length === 0 ? (
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <p className="text-muted">Nenhum ativo com estes filtros.</p>
          <button
            type="button"
            onClick={() => {
              setSearch("");
              setOnlyMissing(false);
            }}
            className={BTN_SECONDARY}
          >
            Limpar filtros
          </button>
        </div>
      ) : (
        <ul className="divide-line @container flex flex-col divide-y">
          {visible.map((item) => {
            const draft = drafts[item.ticker] ?? savedDraft(item);
            const changed = !sameDraft(draft, savedDraft(item));
            const update = (patch: Partial<Draft>) => {
              const next = { ...draft, ...patch };
              const rest = { ...drafts };
              if (sameDraft(next, savedDraft(item))) delete rest[item.ticker];
              else rest[item.ticker] = next;
              setDrafts(rest);
            };
            const autoLabel = `Automática (${item.region_auto ? item.region : "pela classe"})`;
            return (
              <li key={item.ticker} className="py-3">
                <fieldset className="m-0 flex min-w-0 flex-col gap-2 border-0 p-0">
                  <legend className="text-sm">
                    <span className="font-semibold">{item.ticker}</span>{" "}
                    <span className="text-muted">
                      {CLASS_LABEL[item.asset_class]}
                      {item.watched && " · acompanhando"}
                    </span>
                    {changed && (
                      <span className="bg-warn-bg text-warn-ink ml-2 rounded-full px-2 py-0.5 text-xs font-medium">
                        não salvo
                      </span>
                    )}
                  </legend>
                  <div className="grid grid-cols-1 gap-2 @md:grid-cols-2 @3xl:grid-cols-4">
                    {TEXT_FIELDS.filter(
                      ([key]) => key !== "category" || item.category || draft.category,
                    ).map(([key, label, list, max]) =>
                      editable(item, key, draft[key]) ? (
                        <label key={key} className="flex flex-col gap-1 text-xs">
                          <span className="text-muted">{label}</span>
                          <input
                            value={draft[key]}
                            maxLength={max}
                            list={list ? `${listId}-${list}` : undefined}
                            onChange={(event) => update({ [key]: event.target.value })}
                            className={FIELD}
                          />
                        </label>
                      ) : (
                        <p key={key} className="flex flex-col gap-1 text-xs">
                          <span className="text-muted">{label}</span>
                          <span className="text-muted py-1.5 text-sm">Não se aplica</span>
                        </p>
                      ),
                    )}
                    <label className="flex flex-col gap-1 text-xs">
                      <span className="text-muted">Região</span>
                      <select
                        value={draft.region}
                        onChange={(event) => update({ region: event.target.value as RegionChoice })}
                        className={FIELD}
                      >
                        <option value="auto">{autoLabel}</option>
                        <option value="nacional">Nacional</option>
                        <option value="internacional">Internacional</option>
                      </select>
                    </label>
                  </div>
                </fieldset>
              </li>
            );
          })}
        </ul>
      )}
      <TickerAliases onChanged={reload} />
      <AssetGroups />
      <datalist id={`${listId}-categoria`}>
        {categoryOptions(items).map((v) => (
          <option key={v} value={v} />
        ))}
      </datalist>
      <datalist id={`${listId}-setor`}>
        {known((i) => i.sector, FII_SECTORS).map((v) => (
          <option key={v} value={v} />
        ))}
      </datalist>
      <datalist id={`${listId}-segmento`}>
        {known((i) => i.segment, FII_SEGMENTS).map((v) => (
          <option key={v} value={v} />
        ))}
      </datalist>
      <datalist id={`${listId}-gestora`}>
        {known((i) => i.manager).map((v) => (
          <option key={v} value={v} />
        ))}
      </datalist>
      <datalist id={`${listId}-administrador`}>
        {known((i) => i.administrator).map((v) => (
          <option key={v} value={v} />
        ))}
      </datalist>
    </div>
  );
}
