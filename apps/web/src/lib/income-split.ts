/**
 * "Dividir por" da análise de proventos: transforma o que cada grupo pagou por mês (vem
 * somado da API) nas partes do gráfico empilhado, com a cor e a ordem de cada uma.
 *
 * - A cor segue o grupo, nunca a posição: classe, tipo e origem (normal x subscrição) têm
 *   cor fixa; o setor e o código têm a da posição dele na lista completa, que não muda ao
 *   trocar os filtros (só cede a vez quando há mais de 7 e duas cores coincidem).
 * - Até 7 partes com cor própria; o resto vai para o cinza, junto em "Demais".
 */
import type { AssetClass, IncomeAnalysis } from "./api";
import { CLASS_COLOR } from "./classes";
import { percentOf, sumMoney, toCents } from "./decimal";
import type { CurrencyCode } from "./format";
import type { IncomeSplit } from "./income-filters";

const COLORS = 7;
const OTHER = "var(--cat-other)";
const KIND_COLOR: Record<string, string> = {
  dividendo: "var(--cat-1)",
  jcp: "var(--cat-2)",
  rendimento: "var(--cat-3)",
};
/** Rendimento normal e de subscrição: duas cores vizinhas na paleta, sempre as mesmas. */
const ORIGIN_COLOR: Record<string, string> = {
  main: "var(--cat-1)",
  subscription: "var(--cat-4)",
};
/** As classes do Tailwind precisam estar escritas por inteiro para entrar no CSS. */
const BACKGROUND: Record<string, string> = {
  "var(--cat-1)": "bg-[var(--cat-1)]",
  "var(--cat-2)": "bg-[var(--cat-2)]",
  "var(--cat-3)": "bg-[var(--cat-3)]",
  "var(--cat-4)": "bg-[var(--cat-4)]",
  "var(--cat-5)": "bg-[var(--cat-5)]",
  "var(--cat-6)": "bg-[var(--cat-6)]",
  "var(--cat-7)": "bg-[var(--cat-7)]",
  [OTHER]: "bg-[var(--cat-other)]",
};

export type SplitPart = {
  /** Os grupos desta parte (mais de um só em "Demais"). */
  keys: string[];
  label: string;
  colorClass: string;
};

/** Cor de cada setor, do que mais pagou para o que menos pagou. */
function sectorColors(keys: string[], every: string[]): Map<string, string> {
  const colors = new Map<string, string>();
  const taken = new Set<number>();
  for (const key of keys) {
    if (taken.size === COLORS) break;
    let slot = Math.max(0, every.indexOf(key)) % COLORS;
    while (taken.has(slot)) slot = (slot + 1) % COLORS;
    taken.add(slot);
    colors.set(key, `var(--cat-${slot + 1})`);
  }
  return colors;
}

export function splitParts(
  data: Pick<IncomeAnalysis, "month_split" | "available_sectors" | "available_codes">,
  split: IncomeSplit,
  currency: CurrencyCode,
  name: (key: string) => string,
  /** Classes criadas pela pessoa: a cor é a da base. */
  custom: readonly { id: string; base_class: AssetClass }[] = [],
): SplitPart[] {
  const totals = new Map<string, bigint>();
  for (const row of data.month_split) {
    if (row.currency !== currency) continue;
    totals.set(row.key, (totals.get(row.key) ?? BigInt(0)) + toCents(row.amount));
  }
  const keys = [...totals.entries()]
    .sort(([a, x], [b, y]) => (x === y ? (a < b ? -1 : 1) : x < y ? 1 : -1))
    .map(([key]) => key);
  // Setor e código têm a cor da posição na lista completa, que não muda ao filtrar.
  const every =
    split === "sector"
      ? data.available_sectors
      : split === "code"
        ? data.available_codes.map((option) => option.code)
        : null;
  const dynamic = every ? sectorColors(keys, every) : null;
  const colorOf = (key: string): string => {
    if (dynamic) return dynamic.get(key) ?? OTHER;
    const fixed: Record<string, string> =
      split === "class" ? CLASS_COLOR : split === "origin" ? ORIGIN_COLOR : KIND_COLOR;
    const base = split === "class" ? custom.find((c) => c.id === key)?.base_class : undefined;
    return fixed[base ?? key] ?? OTHER;
  };
  const own = keys.filter((key) => colorOf(key) !== OTHER);
  const rest = keys.filter((key) => colorOf(key) === OTHER);
  const parts = own
    .map((key) => ({ keys: [key], label: name(key), color: colorOf(key) }))
    // Na ordem da paleta: é entre vizinhas que ela foi validada para daltonismo.
    .sort((a, b) => (a.color < b.color ? -1 : 1));
  if (rest.length > 0) {
    parts.push({
      keys: rest,
      // "Outros" é uma classe e pode ser um setor escrito pela pessoa.
      label: rest.length === 1 ? name(rest[0]) : "Demais",
      color: OTHER,
    });
  }
  return parts.map(({ color, ...part }) => ({ ...part, colorClass: BACKGROUND[color] }));
}

/** As linhas de cada mês da moeda, separadas numa passada só. */
export function rowsByMonth(
  data: Pick<IncomeAnalysis, "month_split">,
  currency: CurrencyCode,
): Map<string, IncomeAnalysis["month_split"]> {
  const months = new Map<string, IncomeAnalysis["month_split"]>();
  for (const row of data.month_split) {
    if (row.currency !== currency) continue;
    const rows = months.get(row.month);
    if (rows) rows.push(row);
    else months.set(row.month, [row]);
  }
  return months;
}

/** Quanto cada parte pagou no mês e a % dela no total do mês (`null` sem provento). */
export function monthParts(
  rows: IncomeAnalysis["month_split"],
  parts: SplitPart[],
): { amount: string; percent: string | null }[] {
  const total = sumMoney(rows.map((r) => r.amount));
  return parts.map((part) => {
    const amount = sumMoney(rows.filter((r) => part.keys.includes(r.key)).map((r) => r.amount));
    const paid = toCents(amount) > BigInt(0);
    return { amount, percent: paid ? percentOf(amount, total, 2) : null };
  });
}
