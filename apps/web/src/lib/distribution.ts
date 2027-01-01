/**
 * Distribuição da carteira (plano 2026-11-28-asset-distribution): agrupa o valor
 * atual de uma moeda por classe, categoria da pessoa, corretora, ativo, setor, segmento, gestora, administrador ou
 * região.
 *
 * - Valor atual: posições abertas a mercado (sem cotação, pelo custo: `positionValue`) e
 *   saldo informado dos investimentos por valor (sem a reserva de emergência e sem os
 *   encerrados), a mesma conta do patrimônio da visão geral e dos pesos. Somas exatas em centavos (`lib/decimal.ts`), nunca com `number`.
 * - Corretora: o valor do ativo se divide pela parte de cada uma (`broker_split`); a renda fixa
 *   entra pela instituição. O que não foi informado é "Sem corretora".
 * - Até `maxSlices` partes; o resto vira "Outros", que diz quem está nele.
 */

import type { AssetClass, AssetProfile, Holding, Position } from "./api";
import { shortCompany } from "./company-name";
import { type ClassKey, classKey, classNameOf } from "./class-key";
import { fromCents, sumMoney } from "./decimal";
import type { CurrencyCode } from "./format";
import { count } from "./plural";
import { positionValue } from "./weights";

export type Dimension =
  | "classe"
  | "categoria"
  | "corretora"
  | "ativo"
  | "setor"
  | "segmento"
  | "gestora"
  | "administrador"
  | "regiao";

export const DIMENSIONS: { id: Dimension; label: string }[] = [
  { id: "classe", label: "Tipo" },
  { id: "categoria", label: "Categoria" },
  { id: "corretora", label: "Corretora" },
  { id: "ativo", label: "Ativo" },
  { id: "setor", label: "Setor" },
  { id: "segmento", label: "Segmento" },
  { id: "regiao", label: "Nacional × internacional" },
  { id: "gestora", label: "Gestora" },
  { id: "administrador", label: "Administrador" },
];

export type RegionId = "nacional" | "internacional";

export type ProfileInfo = {
  sector: string | null;
  segment: string | null;
  /** Nome que a pessoa deu; ausente = sem categoria. */
  category?: string | null;
  manager: string | null;
  administrator?: string | null;
  /** Só a região **escolhida** pela pessoa; sem ela, vale `defaultRegion` da posição. */
  region?: RegionId;
};

export type DistributionInput = {
  currency: CurrencyCode;
  dimension: Dimension;
  positions: Pick<
    Position,
    | "ticker"
    | "market_value"
    | "total_cost"
    | "currency"
    | "asset_class"
    | "custom_class"
    | "broker_split"
  >[];
  holdings: (Pick<
    Holding,
    | "name"
    | "current_value"
    | "currency"
    | "asset_class"
    | "custom_class"
    | "is_emergency_reserve"
    | "closed"
  > &
    Partial<Pick<Holding, "institution">>)[];
  profiles: Record<string, ProfileInfo>;
  /** Só esta classe (ex.: só FIIs); ausente = a carteira toda. */
  assetClass?: ClassKey | null;
  maxSlices?: number;
};

/** Uma linha da lista: todas as partes, inclusive as que a rosca junta em "Outros". */
export type Part = {
  key: string;
  label: string;
  amount: string;
  percent: number;
  /** Entra no "Outros" da rosca (a lista mostra, com a cor dele). */
  folded: boolean;
};

export type Slice = {
  key: string;
  label: string;
  amount: string;
  /** % do total, uma casa (para a lista e o leitor de tela). */
  percent: number;
  other?: boolean;
  /** Em "Outros": os nomes que ele junta. */
  members?: string[];
};

const ZERO = BigInt(0);
/** Classes que têm gestora (fundos); o resto é "Não se aplica". */
export const FUND_CLASSES: AssetClass[] = ["fiis", "etfs", "etfs_exterior", "fundos"];
/** Administrador é figura do fundo brasileiro (registrado na CVM): ETF no exterior não tem. */
const ADMINISTERED: AssetClass[] = ["fiis", "etfs", "fundos"];

/** Se gestora ou administrador fazem sentido para a classe. */
export function fieldApplies(assetClass: AssetClass, field: "manager" | "administrator"): boolean {
  return (field === "manager" ? FUND_CLASSES : ADMINISTERED).includes(assetClass);
}
export const NOT_APPLICABLE = "Não se aplica";
export const NO_BROKER = "Sem corretora";
export const NO_CATEGORY = "Sem categoria";
const FOREIGN: AssetClass[] = ["bdrs", "stocks", "etfs_exterior", "reits"];
const BY_VALUE = "Renda fixa e outros";
const REGION_LABEL: Record<RegionId, string> = {
  nacional: "Nacional",
  internacional: "Internacional",
};

/** A mesma regra da API (`domain/portfolio/profile.py`), para ativo sem cadastro. */
export function defaultRegion(assetClass: AssetClass, currency: CurrencyCode): RegionId {
  return currency !== "BRL" || FOREIGN.includes(assetClass) ? "internacional" : "nacional";
}

export function positionLabel(
  position: DistributionInput["positions"][number],
  dimension: Exclude<Dimension, "corretora">,
  profile: ProfileInfo | undefined,
): string {
  switch (dimension) {
    case "classe":
      return classNameOf(position);
    case "categoria":
      return profile?.category ?? NO_CATEGORY;
    case "ativo":
      return position.ticker;
    case "setor":
      return profile?.sector ?? "Sem setor";
    case "segmento":
      return profile?.segment ?? "Sem segmento";
    case "gestora":
      if (!fieldApplies(position.asset_class, "manager")) return NOT_APPLICABLE;
      return profile?.manager ? shortCompany(profile.manager) : "Sem gestora";
    case "administrador":
      if (!fieldApplies(position.asset_class, "administrator")) return NOT_APPLICABLE;
      return profile?.administrator ? shortCompany(profile.administrator) : "Sem administrador";
    case "regiao":
      return REGION_LABEL[
        profile?.region ?? defaultRegion(position.asset_class, position.currency)
      ];
  }
}

export function holdingLabel(holding: DistributionInput["holdings"][number], dimension: Dimension) {
  switch (dimension) {
    case "classe":
      return classNameOf(holding);
    case "corretora":
      return holding.institution?.trim() || NO_BROKER;
    case "ativo":
      return holding.name;
    case "regiao":
      return REGION_LABEL[defaultRegion(holding.asset_class, holding.currency)];
    default:
      return BY_VALUE;
  }
}

/** O valor do ativo dividido pelas corretoras, em centavos exatos: o que sobra do
 * arredondamento fica na maior parte, e a soma é sempre o valor inteiro. */
export function brokerAmounts(
  value: string,
  split: Position["broker_split"],
): { label: string; amount: string }[] {
  const parts = split?.length ? split : [{ broker: null, pct: "100" }];
  const total = cents(value);
  const amounts = parts.map(
    ({ pct }) => (total * BigInt(Math.round(Number(pct) * 10000))) / BigInt(1000000),
  );
  amounts[0] += total - amounts.reduce((sum, amount) => sum + amount, ZERO);
  return parts.map(({ broker }, index) => ({
    label: broker ?? NO_BROKER,
    amount: fromCents(amounts[index]),
  }));
}

/** A visão diz algo? "Gestora" só com ações (não se aplica) ou só com renda fixa não diz, nem
 * "Categoria" antes de a pessoa criar a primeira. */
export function saysSomething(parts: Pick<Part, "label">[]): boolean {
  return parts.some((part) => ![NOT_APPLICABLE, BY_VALUE, NO_CATEGORY].includes(part.label));
}

/**
 * O cadastro no formato da distribuição. A região automática da API usa a moeda da posição
 * aberta; aqui só a escolhida vale e o resto sai de `defaultRegion` com a moeda de cada
 * posição (ativo em duas moedas).
 */
export function profileMap(
  items: Pick<
    AssetProfile,
    | "ticker"
    | "sector"
    | "segment"
    | "category"
    | "manager"
    | "administrator"
    | "region"
    | "region_auto"
  >[],
): Record<string, ProfileInfo> {
  return Object.fromEntries(
    items.map((item) => [
      item.ticker,
      {
        sector: item.sector,
        segment: item.segment,
        category: item.category,
        manager: item.manager,
        administrator: item.administrator,
        region: item.region_auto ? undefined : item.region,
      },
    ]),
  );
}

/** Quanto há em cada região, numa moeda: a mesma conta da visão "Nacional × internacional". */
export function regionAmounts(
  input: Pick<DistributionInput, "currency" | "positions" | "holdings" | "profiles">,
): Record<RegionId, string> {
  const { parts } = distribution({ ...input, dimension: "regiao" });
  const of = (region: RegionId) =>
    parts.find((part) => part.label === REGION_LABEL[region])?.amount ?? "0.00";
  return { nacional: of("nacional"), internacional: of("internacional") };
}

const isPositive = (amount: string) => /^\d/.test(amount) && /[1-9]/.test(amount);

export function distribution(input: DistributionInput): {
  total: string;
  slices: Slice[];
  parts: Part[];
  /** Posições somadas a mercado e pelo custo (sem cotação). */
  quoted: number;
  atCost: number;
} {
  const { currency, dimension, profiles } = input;
  const only = input.assetClass ?? null;
  const groups = new Map<string, string[]>();
  const add = (label: string, amount: string) =>
    groups.set(label, [...(groups.get(label) ?? []), amount]);
  let quoted = 0;
  let atCost = 0;
  for (const position of input.positions) {
    const value = positionValue(position);
    if (position.currency !== currency || !isPositive(value)) continue;
    if (only && classKey(position) !== only) continue;
    if (dimension === "corretora") {
      for (const part of brokerAmounts(value, position.broker_split)) {
        if (isPositive(part.amount)) add(part.label, part.amount);
      }
    } else {
      add(positionLabel(position, dimension, profiles[position.ticker]), value);
    }
    if (position.market_value === null) atCost += 1;
    else quoted += 1;
  }
  for (const holding of input.holdings) {
    if (holding.currency !== currency || holding.is_emergency_reserve || holding.closed) continue;
    if (only && classKey(holding) !== only) continue;
    if (!isPositive(holding.current_value)) continue;
    add(holdingLabel(holding, dimension), holding.current_value);
  }
  const all = [...groups.entries()]
    .map(([label, amounts]) => ({ label, amount: sumMoney(amounts) }))
    .sort((a, b) => compareMoney(b.amount, a.amount) || a.label.localeCompare(b.label, "pt-BR"));
  const total = sumMoney(all.map((group) => group.amount));
  const max = input.maxSlices ?? 6;
  const shown = all.length > max + 1 ? all.slice(0, max) : all;
  const rest = all.slice(shown.length);
  const slices: Slice[] = shown.map((group) => ({
    key: group.label,
    label: group.label,
    amount: group.amount,
    percent: sharePercent(group.amount, total),
  }));
  if (rest.length > 0) {
    const amount = sumMoney(rest.map((group) => group.amount));
    slices.push({
      key: "__outros__",
      label: "Outros",
      amount,
      percent: sharePercent(amount, total),
      other: true,
      members: rest.map((group) => group.label),
    });
  }
  const parts: Part[] = all.map((group, index) => ({
    key: group.label,
    label: group.label,
    amount: group.amount,
    percent: sharePercent(group.amount, total),
    folded: index >= shown.length,
  }));
  return { total, slices, parts, quoted, atCost };
}

/** Por qual valor os ativos da bolsa entraram na conta. */
export function distributionBasis({ quoted, atCost }: { quoted: number; atCost: number }): string {
  if (atCost === 0) return "Ativos pelo valor de mercado.";
  if (quoted === 0) return "Ativos pelo custo (sem cotação).";
  const missing = count(atCost, "ativo sem cotação entra", "ativos sem cotação entram");
  return `Ativos pelo valor de mercado; ${missing} pelo custo.`;
}

const cents = (value: string) => BigInt(sumMoney([value]).replace(".", ""));

/** % de `part` sobre `whole` com uma casa, arredondada (meio para cima), em inteiros: a
 * lista não soma 99,9% por truncar e uma fatia pequena não vira "0,0%" à toa. */
export function sharePercent(part: string, whole: string): number {
  const total = cents(whole);
  if (total <= ZERO) return 0;
  const tenths = (cents(part) * BigInt(2000) + total) / (total * BigInt(2));
  return Number(tenths) / 10;
}

/** Compara dois valores decimais em string ("1500.50") sem passar por `number`. */
function compareMoney(a: string, b: string): number {
  const difference = cents(a) - cents(b);
  return difference > ZERO ? 1 : difference < ZERO ? -1 : 0;
}
