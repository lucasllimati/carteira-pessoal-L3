/**
 * Número mágico e metas por ativo: textos, filtros, ordem e somas. Os números chegam
 * prontos da API (strings decimais); aqui nada é calculado com `number`.
 */
import { type ClassKey, classKey, classNameOf } from "./class-key";
import { convertMoney } from "./decimal";
import { compareDecimal } from "./analysis";
import type { AssetGoal, AssetGoalKind, MagicAsset, MagicBasis, MagicBasisKey } from "./api";
import { CLASSES_BY_CURRENCY } from "./classes";
import { sumMoney } from "./decimal";
import type { CurrencyCode } from "./format";
import { DECIMAL_HINT, parseDecimalInput } from "./forms";

export const MAX_STEPS = 10;
// "10.000": em meta é sempre milhar (metas são números redondos; o formulário mostra o que leu).
const GROUPED = /^(?:R\$|US\$)?\s*[1-9]\d{0,2}(?:\.\d{3})+$/i;

export const BASES: MagicBasisKey[] = ["year_average", "last_payment", "twelve_months"];

export const BASIS_LABEL: Record<MagicBasisKey, string> = {
  year_average: "Média do ano",
  last_payment: "Último rendimento",
  twelve_months: "Média de 12 meses",
};

/** Como a base é calculada; `month` é o mês atual da API ("2026-12"). */
export function basisExplanation(basis: MagicBasisKey, month: string): string {
  if (basis === "year_average") {
    return `Tudo o que cada cota pagou desde janeiro ÷ ${Number(month.slice(5, 7))} (o mês atual).`;
  }
  if (basis === "last_payment") {
    return "O que cada cota pagou na data de pagamento mais recente (nos últimos 12 meses).";
  }
  return "O que cada cota pagou nos últimos 12 meses ÷ 12.";
}

export function filterAssets(
  assets: MagicAsset[],
  /** `currency` nula = as duas moedas. */
  filter: { currency: CurrencyCode | null; assetClass: ClassKey | null },
): MagicAsset[] {
  return assets.filter(
    (a) =>
      (filter.currency === null || a.currency === filter.currency) &&
      (filter.assetClass === null || classKey(a) === filter.assetClass),
  );
}

/** As classes com ativo, na ordem de exibição; a criada pela pessoa vem depois da base. */
export function classCountsOf(
  assets: MagicAsset[],
  currency: CurrencyCode | null,
): { key: ClassKey; name: string; count: number }[] {
  const order = (["BRL", "USD"] as const).flatMap((c) => CLASSES_BY_CURRENCY[c]);
  const found = new Map<ClassKey, { key: ClassKey; name: string; count: number; at: number }>();
  for (const a of filterAssets(assets, { currency, assetClass: null })) {
    const key = classKey(a);
    const same = found.get(key);
    if (same) same.count += 1;
    else {
      const at = order.indexOf(a.asset_class) + (a.custom_class ? 0.5 : 0);
      found.set(key, { key, name: classNameOf(a), count: 1, at });
    }
  }
  return [...found.values()]
    .sort((a, b) => a.at - b.at || a.name.localeCompare(b.name, "pt-BR"))
    .map(({ key, name, count }) => ({ key, name, count }));
}

/** O que falta e o rendimento em reais, para somar e ordenar ativos das duas moedas. */
export function magicInReais(asset: MagicAsset, rate: string): MagicAsset {
  if (asset.currency === "BRL") return asset;
  const convert = (basis: MagicBasis | null) =>
    basis && {
      ...basis,
      income: convertMoney(basis.income, rate),
      missing_cost: basis.missing_cost && convertMoney(basis.missing_cost, rate),
    };
  return {
    ...asset,
    bases: {
      last_payment: convert(asset.bases.last_payment),
      year_average: convert(asset.bases.year_average),
      twelve_months: convert(asset.bases.twelve_months),
    },
    goal: asset.goal && {
      ...asset.goal,
      missing_cost: asset.goal.missing_cost && convertMoney(asset.goal.missing_cost, rate),
    },
  };
}

export type MagicSort = "ticker" | "closest" | "cheapest";

export const MAGIC_SORT_LABEL: Record<MagicSort, string> = {
  ticker: "Código (A–Z)",
  closest: "Mais perto do número mágico",
  cheapest: "Menor valor para chegar lá",
};

export function isReached(basis: MagicBasis | null): boolean {
  return basis !== null && basis.magic_number !== null && basis.missing_quantity === "0";
}

/** Sem número vai para o fim; em "menor valor", quem já chegou fica depois dos que faltam. */
export function sortAssets(
  assets: MagicAsset[],
  sort: MagicSort,
  basis: MagicBasisKey,
): MagicAsset[] {
  const byTicker = [...assets].sort((a, b) => a.ticker.localeCompare(b.ticker));
  if (sort === "ticker") return byTicker;
  const rank = (asset: MagicAsset) => {
    const view = asset.bases[basis];
    if (view === null || view.magic_number === null) return 2;
    return sort === "cheapest" && isReached(view) ? 1 : 0;
  };
  return byTicker.sort((a, b) => {
    const group = rank(a) - rank(b);
    if (group !== 0 || rank(a) !== 0) return group;
    const [x, y] = [a.bases[basis], b.bases[basis]];
    return sort === "closest"
      ? compareDecimal(y?.progress_pct ?? "0", x?.progress_pct ?? "0")
      : compareDecimal(x?.missing_cost ?? "0", y?.missing_cost ?? "0");
  });
}

export function magicSummary(assets: MagicAsset[], basis: MagicBasisKey) {
  const views = assets.map((a) => a.bases[basis]).filter((view) => view !== null);
  const numbered = views.filter((view) => view.magic_number !== null);
  return {
    withNumber: numbered.length,
    reached: numbered.filter(isReached).length,
    missingCost: sumMoney(numbered.map((view) => view.missing_cost ?? "0")),
    income: sumMoney(views.map((view) => view.income)),
  };
}

export function goalsSummary(assets: MagicAsset[]) {
  const goals = assets.map((a) => a.goal).filter((goal) => goal !== null);
  return {
    total: goals.length,
    done: goals.filter((goal) => goal.done).length,
    missingCost: sumMoney(goals.filter((g) => !g.done).map((g) => g.missing_cost ?? "0")),
  };
}

export function goalStepText(goal: AssetGoal): string {
  if (goal.done) {
    return goal.steps.length === 1 ? "meta alcançada" : "todas as etapas alcançadas";
  }
  if (goal.steps.length === 1) return "meta única";
  const active = goal.steps.findIndex((step) => !step.reached);
  return `etapa ${active + 1} de ${goal.steps.length}`;
}

/** Etapas digitadas → strings decimais em ordem e sem repetir, ou a mensagem do erro. */
export function parseSteps(
  kind: AssetGoalKind,
  fields: string[],
): { steps: string[] } | { error: string } {
  const typed = fields.map((field) => field.trim()).filter((field) => field !== "");
  if (typed.length === 0) return { error: "Informe pelo menos uma etapa." };
  const parsed: string[] = [];
  for (const field of typed) {
    const typedValue = GROUPED.test(field) ? field.replace(/\./g, "") : field;
    const value = parseDecimalInput(typedValue, kind === "value" ? 2 : 10);
    if (value === null) return { error: `Etapa inválida: "${field}"; ${DECIMAL_HINT}.` };
    if (compareDecimal(value, "0") <= 0) return { error: "Cada etapa precisa ser maior que zero." };
    if (!parsed.some((other) => compareDecimal(other, value) === 0)) parsed.push(value);
  }
  if (parsed.length > MAX_STEPS) return { error: `A meta tem no máximo ${MAX_STEPS} etapas.` };
  return { steps: parsed.sort(compareDecimal) };
}

/** O que o nível quer dizer: quantas cotas o rendimento compra por mês (ou por pagamento). */
export function levelMeaning(level: number, basis: MagicBasisKey): string {
  const per = basis === "last_payment" ? "por pagamento" : "por mês";
  return `compra ${level} ${level === 1 ? "cota" : "cotas"} ${per}`;
}

/** O que já foi alcançado, para o aviso da Visão geral. */
export function milestones(assets: MagicAsset[], basis: MagicBasisKey) {
  const tickers = (keep: (asset: MagicAsset) => boolean) =>
    assets
      .filter(keep)
      .map((a) => a.ticker)
      .sort((a, b) => a.localeCompare(b));
  return {
    goalsDone: tickers((a) => a.goal?.done === true),
    magicReached: tickers((a) => isReached(a.bases[basis])),
  };
}
