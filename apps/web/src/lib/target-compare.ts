/**
 * Atual × meta na distribuição da carteira (aba Risco): para cada parte (classe ou ativo de
 * uma classe), o valor de hoje, a meta, quanto falta ou sobra e as duas roscas, a de hoje e
 * a da meta ("posição ideal"), com as mesmas cores.
 *
 * Só conta o que a pessoa definiu em Metas (nada de meta inventada); "sem meta" não é "meta
 * zero". Dinheiro em centavos inteiros (`BigInt`, `lib/decimal.ts`; o valor da meta arredonda
 * meio para o par, como a API), meta em centésimos de % (`percentToHundredths`): nunca
 * `number` nas contas de valor.
 */

import type { ClassSlice, Holding, Position, TickerTarget } from "./api";
import { type ClassKey, classKey, classNameOf } from "./class-key";
import { percentToHundredths } from "./classes";
import { fromCents, percentOfMoney, toCents } from "./decimal";
import { sharePercent, type Dimension } from "./distribution";
import type { CurrencyCode } from "./format";
import { positionValue } from "./weights";

const ZERO = BigInt(0);

export const OTHER_KEY = "__outros__";
export const UNSET_KEY = "__sem_meta__";
/** Até 6 partes com cor; o resto vira "Outros" nas duas roscas (a tabela mostra todas). */
export const MAX_COMPARE_SLICES = 6;

/** Quem entra na conta: valor de hoje de uma parte. */
export type CompareItem = { key: string; label: string; amount: string };
/** Meta de uma parte, em centésimos de % (6000 = 60%). */
export type TargetEntry = { key: string; label: string; hundredths: number };

export type CompareRow = {
  key: string;
  label: string;
  /** Valor de hoje ("0.00" quando só existe a meta). */
  amount: string;
  /** % de hoje sobre o total da vista, uma casa. */
  percent: number;
  /** Meta em centésimos de %; null = sem meta. */
  target: number | null;
  /** Valor da meta no total da vista, em centavos arredondados. */
  targetAmount: string | null;
  /** Meta − hoje: positivo = falta, negativo = sobra; null = sem meta. */
  gap: string | null;
  /** Tem meta mas nada investido ainda. */
  empty: boolean;
};

export type Comparison = {
  total: string;
  rows: CompareRow[];
  /** Soma das metas, em centésimos de %. */
  targetSum: number;
  /** Quem tem valor e não tem meta. */
  unset: string[];
};

/** Parte de uma rosca. `colorIndex` é o da linha: a mesma cor nas duas roscas e na tabela. */
export type CompareSlice = {
  key: string;
  label: string;
  /** 0–100. */
  percent: number;
  amount: string;
  colorIndex: number;
  other?: boolean;
  /** A fatia "Sem meta" da rosca da meta (a cor do fundo da rosca). */
  unset?: boolean;
};

export function compareWithTargets(items: CompareItem[], targets: TargetEntry[]): Comparison {
  const total = items.reduce((sum, entry) => sum + toCents(entry.amount), ZERO);
  const totalText = fromCents(total);
  const wanted = new Map<string, TargetEntry>();
  for (const entry of targets) if (entry.hundredths > 0) wanted.set(entry.key, entry);

  const rows: CompareRow[] = items.map((entry) => {
    const meta = wanted.get(entry.key);
    return row(entry, meta?.hundredths ?? null, totalText, false);
  });
  const present = new Set(items.map((entry) => entry.key));
  const onlyTarget = [...wanted.values()]
    .filter((entry) => !present.has(entry.key))
    .sort((a, b) => b.hundredths - a.hundredths || a.label.localeCompare(b.label, "pt-BR"));
  for (const entry of onlyTarget) {
    rows.push(
      row(
        { key: entry.key, label: entry.label, amount: "0.00" },
        entry.hundredths,
        totalText,
        true,
      ),
    );
  }

  const targetSum = [...wanted.values()].reduce((sum, entry) => sum + entry.hundredths, 0);
  const unset = rows.filter((entry) => entry.target === null).map((entry) => entry.label);
  return { total: totalText, rows, targetSum, unset };
}

function row(
  entry: CompareItem,
  hundredths: number | null,
  total: string,
  empty: boolean,
): CompareRow {
  const base = {
    key: entry.key,
    label: entry.label,
    amount: fromCents(toCents(entry.amount)),
    percent: sharePercent(entry.amount, total),
    empty,
  };
  if (hundredths === null) return { ...base, target: null, targetAmount: null, gap: null };
  const wanted = percentOfMoney(total, hundredths); // centavos, meio para o par
  return {
    ...base,
    target: hundredths,
    targetAmount: wanted,
    gap: fromCents(toCents(wanted) - toCents(entry.amount)),
  };
}

/**
 * As duas roscas: hoje e meta, na mesma ordem e com as mesmas cores. Passando de `max`
 * partes, o resto vira "Outros" nas duas. Na da meta, o que falta para 100% é "Sem meta".
 */
export function compareSlices(
  comparison: Comparison,
  max: number = MAX_COMPARE_SLICES,
): { current: CompareSlice[]; target: CompareSlice[] } {
  const { rows } = comparison;
  const folded = rows.length > max + 1;
  const shown = folded ? rows.slice(0, max) : rows;
  const rest = folded ? rows.slice(max) : [];

  const current: CompareSlice[] = shown
    .filter((entry) => !entry.empty)
    .map((entry) => ({
      key: entry.key,
      label: entry.label,
      percent: entry.percent,
      amount: entry.amount,
      colorIndex: rows.indexOf(entry),
    }));
  const target: CompareSlice[] = shown
    .filter((entry) => entry.target !== null && entry.targetAmount !== null)
    .map((entry) => ({
      key: entry.key,
      label: entry.label,
      percent: (entry.target ?? 0) / 100,
      amount: entry.targetAmount ?? "0.00",
      colorIndex: rows.indexOf(entry),
    }));

  const restNow = rest.filter((entry) => !entry.empty);
  if (restNow.length > 0) {
    const amount = fromCents(restNow.reduce((sum, entry) => sum + toCents(entry.amount), ZERO));
    current.push({
      key: OTHER_KEY,
      label: "Outros",
      percent: sharePercent(amount, comparison.total),
      amount,
      colorIndex: max,
      other: true,
    });
  }
  const restTarget = rest.filter((entry) => entry.target !== null);
  if (restTarget.length > 0) {
    const hundredths = restTarget.reduce((sum, entry) => sum + (entry.target ?? 0), 0);
    const amount = fromCents(
      restTarget.reduce((sum, entry) => sum + toCents(entry.targetAmount ?? "0.00"), ZERO),
    );
    target.push({
      key: OTHER_KEY,
      label: "Outros",
      percent: hundredths / 100,
      amount,
      colorIndex: max,
      other: true,
    });
  }
  const missing = 10000 - comparison.targetSum;
  if (comparison.targetSum > 0 && missing > 0) {
    const set = target.reduce((sum, entry) => sum + toCents(entry.amount), ZERO);
    target.push({
      key: UNSET_KEY,
      label: "Sem meta",
      percent: missing / 100,
      amount: fromCents(toCents(comparison.total) - set),
      colorIndex: max,
      unset: true,
    });
  }
  return { current, target };
}

export type GapWords = { kind: "falta" | "sobra" | "na-meta"; amount: string };

/** Diferença em palavras (nunca só pela cor): falta, sobra ou na meta; `amount` sem sinal. */
export function gapWords(gap: string | null): GapWords | null {
  if (gap === null) return null;
  const cents = toCents(gap);
  if (cents === ZERO) return { kind: "na-meta", amount: "0.00" };
  return cents > ZERO
    ? { kind: "falta", amount: fromCents(cents) }
    : { kind: "sobra", amount: fromCents(-cents) };
}

/** Metas das classes da moeda (a rosca "Tipo"), pelo nome com que a classe aparece na rosca. */
export function classTargets(classes: ClassSlice[], currency: CurrencyCode): TargetEntry[] {
  const out: TargetEntry[] = [];
  for (const entry of classes) {
    if (entry.currency !== currency || entry.target_pct === null) continue;
    const hundredths = percentToHundredths(entry.target_pct);
    if (hundredths === null || hundredths === 0) continue;
    const label = classNameOf(entry);
    out.push({ key: label, label, hundredths });
  }
  return out;
}

/** Ativos com posição de uma classe e moeda, pelo valor de hoje (o custo sem cotação). */
export function tickerItems(
  positions: Pick<
    Position,
    "ticker" | "market_value" | "total_cost" | "currency" | "asset_class" | "custom_class"
  >[],
  currency: CurrencyCode,
  assetClass: ClassKey,
): CompareItem[] {
  const items: CompareItem[] = [];
  for (const position of positions) {
    if (position.currency !== currency || classKey(position) !== assetClass) continue;
    const amount = positionValue(position);
    if (toCents(amount) <= ZERO) continue;
    items.push({ key: position.ticker, label: position.ticker, amount });
  }
  const bigger = (a: CompareItem, b: CompareItem) => {
    const difference = toCents(b.amount) - toCents(a.amount);
    return difference > ZERO ? 1 : difference < ZERO ? -1 : 0;
  };
  return items.sort((a, b) => bigger(a, b) || a.label.localeCompare(b.label, "pt-BR"));
}

/** Metas por ativo (dentro da classe, somam 100%) da classe e moeda. */
export function tickerTargetsOf(
  targets: TickerTarget[],
  currency: CurrencyCode,
  assetClass: ClassKey,
): TargetEntry[] {
  const out: TargetEntry[] = [];
  for (const entry of targets) {
    if (entry.currency !== currency || classKey(entry) !== assetClass) continue;
    const hundredths = percentToHundredths(entry.target_pct);
    if (hundredths === null || hundredths === 0) continue;
    out.push({ key: entry.ticker, label: entry.ticker, hundredths });
  }
  return out;
}

const NAMES_SHOWN = 3;

/** "Sem meta definida: A, B e C." (ou "… A, B, C e mais 2."); null quando todo mundo tem meta. */
export function unsetNote(names: string[]): string | null {
  if (names.length === 0) return null;
  const shown = names.slice(0, NAMES_SHOWN);
  const more = names.length - shown.length;
  const list =
    more > 0
      ? `${shown.join(", ")} e mais ${more}`
      : shown.length > 1
        ? `${shown.slice(0, -1).join(", ")} e ${shown[shown.length - 1]}`
        : shown[0];
  return `Sem meta definida: ${list}.`;
}

/** Meta em centésimos de %: 2500 -> "25%", 1250 -> "12,5%", 1005 -> "10,05%". */
export function formatTarget(hundredths: number): string {
  return `${(hundredths / 100).toLocaleString("pt-BR", { maximumFractionDigits: 2 })}%`;
}

/** Aviso quando as metas não fecham 100% (o que falta ou passa); null com 0 ou 100%. */
export function targetSumNote(sum: number): string | null {
  if (sum === 0 || sum === 10000) return null;
  const gap = formatTarget(Math.abs(10000 - sum));
  return sum < 10000
    ? `As metas somam ${formatTarget(sum)}: faltam ${gap} para 100%.`
    : `As metas somam ${formatTarget(sum)}: passam ${gap} de 100%.`;
}

export type TargetView =
  { ready: true; comparison: Comparison; notes: string[] } | { ready: false; hint: string | null };

export const SET_TARGETS = "Defina as metas em Posições, na aba Balanceamento, para comparar.";
const PICK_CLASS = "Escolha uma classe para comparar os ativos com as metas deles.";
const BY_VALUE_NOTE = "Investimentos por valor desta classe ficam de fora da comparação.";
const NOTHING: TargetView = { ready: false, hint: null };

/**
 * O que a comparação com a meta pode mostrar na vista de agora: o tipo (com as metas das
 * classes) ou os ativos de uma classe (com as metas dos ativos). Nas outras vistas não há
 * meta; sem meta definida, diz o que fazer em vez de esconder o botão em silêncio.
 */
export function targetView(input: {
  dimension: Dimension;
  chosenClass: ClassKey | null;
  /** As classes presentes na moeda (com posição ou investimento). */
  classes: ClassKey[];
  currency: CurrencyCode;
  positions: Position[];
  holdings: Holding[];
  classSlices: ClassSlice[];
  tickerTargets: TickerTarget[];
  /** As partes do tipo, como a rosca normal as calcula (com os investimentos por valor). */
  parts: CompareItem[];
}): TargetView {
  const { dimension, currency } = input;
  if (dimension === "classe") {
    if (input.chosenClass !== null) return NOTHING;
    const targets = classTargets(input.classSlices, currency);
    if (targets.length === 0)
      return input.classes.length < 2 ? NOTHING : { ready: false, hint: SET_TARGETS };
    if (input.classes.length < 2 && targets.length < 2) return NOTHING;
    const items = input.parts.map(({ key, label, amount }) => ({ key, label, amount }));
    return { ready: true, comparison: compareWithTargets(items, targets), notes: [] };
  }
  if (dimension !== "ativo") return NOTHING;
  const assetClass = input.chosenClass ?? (input.classes.length === 1 ? input.classes[0] : null);
  if (assetClass === null) return { ready: false, hint: PICK_CLASS };
  const targets = tickerTargetsOf(input.tickerTargets, currency, assetClass);
  if (targets.length === 0) return { ready: false, hint: SET_TARGETS };
  const items = tickerItems(input.positions, currency, assetClass);
  if (items.length === 0) return NOTHING; // só investimentos por valor: não há ativo para comparar
  const byValue = input.holdings.some(
    (h) =>
      h.currency === currency && classKey(h) === assetClass && !h.is_emergency_reserve && !h.closed,
  );
  return {
    ready: true,
    comparison: compareWithTargets(items, targets),
    notes: byValue ? [BY_VALUE_NOTE] : [],
  };
}
