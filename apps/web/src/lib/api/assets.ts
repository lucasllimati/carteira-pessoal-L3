/** Cadastro dos ativos, códigos antigos e grupos. */
import type { CurrencyCode } from "../format";
import type { AssetGroup } from "../income-groups";
import { postJson, request } from "./client";
import type { AssetClass } from "./portfolio";

// Cadastro dos ativos (plano 2026-11-28-asset-distribution, ADR 0012).
export type AssetProfile = {
  ticker: string;
  asset_class: AssetClass;
  currency: CurrencyCode;
  /** Só acompanhado: não está na carteira. */
  watched?: boolean;
  sector: string | null;
  segment: string | null;
  manager: string | null;
  administrator: string | null;
  region: "nacional" | "internacional";
  /** A região veio da regra automática (classe e moeda), não de uma escolha. */
  region_auto: boolean;
  /** CNPJ da empresa ou do fundo (14 posições, sem pontuação), para a ficha do IRPF. */
  cnpj: string | null;
  /** Razão social (nome da fonte pagadora na declaração). */
  legal_name: string | null;
  /** Anotações livres da pessoa sobre o ativo (até 1000 caracteres). */
  notes?: string | null;
  /** Taxa de administração ao ano (%), digitada pela pessoa. */
  annual_fee_pct?: string | null;
  /** Categoria com o nome que a pessoa quiser: só agrupa a distribuição (imposto e metas seguem a classe). */
  category?: string | null;
};
export type AssetProfileInput = {
  category: string | null;
  sector: string | null;
  segment: string | null;
  manager: string | null;
  administrator: string | null;
  /** `null` = automática. */
  region: "nacional" | "internacional" | null;
  cnpj?: string | null;
  legal_name?: string | null;
};
export type ProfileSuggestion = {
  /** Ações com setor e segmento novos (B3). */
  filled: number;
  /** Ações, BDRs, stocks e REITs que nem a B3 nem o Yahoo responderam. */
  failed: string[];
  /** Ações, BDRs, stocks e REITs com setor e segmento novos (Yahoo). */
  companies_filled: number;
  /** FIIs e ETFs com gestora e administrador novos (dados abertos da CVM). */
  funds_filled: number;
  funds_failed: string[];
  /** FIIs, Fiagros, ETFs e cripto com setor e segmento novos, da lista fixa (nada sai). */
  known_filled: number;
};
export const getAssetProfiles = () => request<AssetProfile[]>("/assets/profiles");
/** Um ativo, também o já vendido (404 se nunca esteve na carteira). */
export const getAssetProfile = (ticker: string) =>
  request<AssetProfile>(`/assets/${encodeURIComponent(ticker)}/profile`);
/** Só as anotações; texto vazio apaga. */
export const saveAssetNotes = (ticker: string, notes: string) =>
  request<AssetProfile>(`/assets/${encodeURIComponent(ticker)}/notes`, {
    method: "PUT",
    body: JSON.stringify({ notes }),
    headers: { "Content-Type": "application/json" },
  });
/** Só a taxa de administração ao ano; `null` apaga. */
export const saveAssetFee = (ticker: string, annualFeePct: string | null) =>
  request<AssetProfile>(`/assets/${encodeURIComponent(ticker)}/fee`, {
    method: "PUT",
    body: JSON.stringify({ annual_fee_pct: annualFeePct }),
    headers: { "Content-Type": "application/json" },
  });
export const saveAssetProfile = (ticker: string, input: AssetProfileInput) =>
  request<AssetProfile>(`/assets/${encodeURIComponent(ticker)}/profile`, {
    method: "PUT",
    body: JSON.stringify(input),
    headers: { "Content-Type": "application/json" },
  });
/** Vários ativos de uma vez, tudo ou nada. Cada item leva o cadastro completo do ativo
 * (o editor manda o salvo com as mudanças por cima): campo vazio apaga. */
export const saveAssetProfiles = (items: (AssetProfileInput & { ticker: string })[]) =>
  request<AssetProfile[]>("/assets/profiles", {
    method: "PUT",
    body: JSON.stringify({ items }),
    headers: { "Content-Type": "application/json" },
  });
export const clearAssetProfile = (ticker: string) =>
  request<void>(`/assets/${encodeURIComponent(ticker)}/profile`, { method: "DELETE" });
/** `cvm`: só a lista fixa e os dados abertos da CVM (nada sai do computador). `todas`:
 * também a B3 e o Yahoo, que recebem só os códigos (no clique ou com as cotações ligadas). */
export const suggestAssetProfiles = (sources: "todas" | "cvm") =>
  postJson<ProfileSuggestion>(`/assets/profiles/suggest?sources=${sources}`, {});

// Troca de código (de-para), ADR 0013: o mesmo papel com outro código, 1 para 1.
export type TickerAlias = { old: string; new: string };
export const listTickerAliases = () => request<TickerAlias[]>("/assets/aliases");
export const addTickerAlias = (old: string, newTicker: string) =>
  request<TickerAlias & { rows: number; twins: number }>("/assets/aliases", {
    method: "PUT",
    body: JSON.stringify({ old, new: newTicker }),
    headers: { "Content-Type": "application/json" },
  });
export const removeTickerAlias = (old: string) =>
  request<void>(`/assets/aliases/${encodeURIComponent(old)}`, { method: "DELETE" });

// Códigos agrupados nos proventos (ADR 0029): HGLG13 conta com HGLG11.
export const listAssetGroups = () => request<AssetGroup[]>("/assets/groups");
export const setAssetGroup = (ticker: string, parent: string) =>
  request<AssetGroup>(`/assets/groups/${encodeURIComponent(ticker)}`, {
    method: "PUT",
    body: JSON.stringify({ parent }),
    headers: { "Content-Type": "application/json" },
  });
export const removeAssetGroup = (ticker: string) =>
  request<void>(`/assets/groups/${encodeURIComponent(ticker)}`, { method: "DELETE" });
