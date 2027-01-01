/**
 * Comparador de renda fixa (caso rf-002): os campos viram o pedido e as respostas viram uma
 * lista do maior líquido para o menor. A conta (bruto, IOF, IR, taxas) vem pronta da API.
 */
import type { FixedIncomeComparison, FixedIncomeCurvePoint, FixedIncomeOutcome } from "./api";
import { subtractMoney, toCents } from "./decimal";
import { describeIndexer, type HoldingIndexer, type IndexKind, parseIndexer } from "./fixed-income";
import { DECIMAL_HINT, parseDecimalInput } from "./forms";

export type CompareProduct = "cdb" | "letter" | "treasury";
export const PRODUCT_LABEL: Record<CompareProduct, string> = {
  cdb: "CDB, RDB, LC ou debênture comum",
  letter: "LCI, LCA, CRI, CRA ou LIG",
  treasury: "Tesouro Direto",
};
const SHORT_LABEL: Record<CompareProduct, string> = {
  cdb: "CDB",
  letter: "LCI/LCA",
  treasury: "Tesouro",
};

export type CompareRow = { id: number; product: CompareProduct; kind: IndexKind; rate: string };
export type CompareInput = {
  amount: string;
  until: string;
  options: { indexer: HoldingIndexer; tax_regime: "regressive" | "flat" }[];
};

/** O pedido com o que o gráfico e o cenário acrescentam. */
export type CompareRequest = CompareInput & {
  days: string[];
  rates_shift: string;
  ipca_shift: string;
};

export const MAX_OPTIONS = 6;
/** Taxas só de exemplo: a pessoa troca pelas que lhe ofereceram. */
export const START_ROWS: CompareRow[] = [
  { id: 1, product: "cdb", kind: "cdi", rate: "100" },
  { id: 2, product: "letter", kind: "cdi", rate: "90" },
  { id: 3, product: "treasury", kind: "selic", rate: "0,1" },
];

export const TERMS = [
  { label: "6 meses", months: 6 },
  { label: "1 ano", months: 12 },
  { label: "2 anos", months: 24 },
  { label: "3 anos", months: 36 },
  { label: "5 anos", months: 60 },
];

/** O mesmo dia, meses depois; no mês mais curto, o último dia dele (31/08 → 28/02). */
export function addMonths(isoDate: string, months: number): string {
  const [year, month, day] = isoDate.split("-").map(Number);
  const last = new Date(Date.UTC(year, month + months, 0)).getUTCDate();
  return new Date(Date.UTC(year, month - 1 + months, Math.min(day, last)))
    .toISOString()
    .slice(0, 10);
}

const DAY = 86_400_000;
const plusDays = (isoDate: string, days: number) =>
  new Date(Date.parse(`${isoDate}T00:00:00Z`) + days * DAY).toISOString().slice(0, 10);

const CURVE_STEPS = 12;
/** Véspera e dia em que a alíquota da tabela regressiva cai: o degrau aparece no desenho. */
const TAX_STEPS = [180, 181, 360, 361, 720, 721];

/** As outras datas de resgate a pedir: o caminho até a data escolhida e os prazos da tabela. */
export function curveDays(today: string, until: string): string[] {
  const total = Math.round((Date.parse(until) - Date.parse(today)) / DAY);
  const path = Array.from({ length: CURVE_STEPS }, (_, i) =>
    Math.max(1, Math.round((total * (i + 1)) / CURVE_STEPS)),
  );
  const steps = [...path, ...TAX_STEPS.filter((days) => days < total)];
  return [
    ...new Set([
      ...steps.map((days) => plusDays(today, days)),
      ...TERMS.map((term) => addMonths(today, term.months)),
    ]),
  ].sort();
}

/** Quanto cada opção fica acima (+) ou abaixo (−) da de referência em cada data. */
export const against = (nets: readonly (string | null)[], base: number): (string | null)[] =>
  nets.map((net) => {
    const reference = nets[base] ?? null;
    return net === null || reference === null ? null : subtractMoney(net, reference);
  });

/** A posição de quem deixa mais dinheiro; `null` sem nenhuma conta. No empate, a primeira. */
export function leaderOf(nets: readonly (string | null)[]): number | null {
  let best: number | null = null;
  nets.forEach((net, i) => {
    if (net !== null && (best === null || toCents(net) > toCents(nets[best] ?? "0"))) best = i;
  });
  return best;
}

/** Quem está na frente em cada trecho do prazo: resgatando de `from` até `until`. */
export function leadership(
  curve: readonly FixedIncomeCurvePoint[],
): { leader: number; from: string; until: string }[] {
  const found: { leader: number; from: string; until: string }[] = [];
  for (const { until, nets } of curve) {
    const leader = leaderOf(nets);
    if (leader === null) continue;
    const last = found.at(-1);
    // Empatado com quem já estava na frente: ele continua.
    if (last && toCents(nets[last.leader] ?? "0") === toCents(nets[leader] ?? "0")) {
      last.until = until;
    } else found.push({ leader, from: until, until });
  }
  return found;
}

/** O pedido pronto, ou o texto do erro. */
export function compareInput(
  fields: { amount: string; until: string; rows: CompareRow[] },
  today: string,
): CompareInput | string {
  const amount = parseDecimalInput(fields.amount, 2);
  if (amount === null || toCents(amount) <= 0) return `Informe o valor a aplicar: ${DECIMAL_HINT}.`;
  if (!fields.until || fields.until <= today) return "Escolha uma data de resgate depois de hoje.";
  const options: CompareInput["options"] = [];
  for (const [index, row] of fields.rows.entries()) {
    const indexer = parseIndexer(row.kind, row.rate);
    if (indexer === null || typeof indexer === "string") {
      return `Opção ${index + 1}: ${indexer ?? "escolha a taxa"}`;
    }
    options.push({ indexer, tax_regime: row.product === "letter" ? "flat" : "regressive" });
  }
  return { amount, until: fields.until, options };
}

export type RankedOption = {
  id: number;
  title: string;
  /** `null`: sem o CDI, o IPCA ou a Selic agora. */
  outcome: FixedIncomeOutcome | null;
  /** O maior líquido (mais de uma, no empate). */
  best: boolean;
};

/** Do maior líquido para o menor; o que não pôde ser calculado fica no fim. */
export function rankOptions(
  rows: CompareRow[],
  input: CompareInput,
  comparison: FixedIncomeComparison,
): RankedOption[] {
  const nets = comparison.results.flatMap((r) => (r ? [toCents(r.net)] : []));
  const top = nets.reduce((max, net) => (net > max ? net : max), BigInt(0));
  return rows
    .map((row, index): RankedOption => {
      const outcome = comparison.results[index] ?? null;
      return {
        id: row.id,
        title: `${SHORT_LABEL[row.product]} · ${describeIndexer(input.options[index].indexer)}`,
        outcome,
        best: outcome !== null && nets.length > 1 && toCents(outcome.net) === top,
      };
    })
    .sort((a, b) => {
      if (!a.outcome || !b.outcome) return Number(!a.outcome) - Number(!b.outcome);
      const difference = toCents(b.outcome.net) - toCents(a.outcome.net);
      return difference > 0 ? 1 : difference < 0 ? -1 : 0;
    });
}
