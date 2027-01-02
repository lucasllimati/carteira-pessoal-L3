/**
 * Classes de ativo (espelham `AssetClass` da API) e validação das metas no formulário.
 * A API confere tudo de novo; aqui as metas são somadas em centésimos inteiros, sem
 * conta com número quebrado.
 */
import type { AssetClass } from "./api";
import type { CurrencyCode } from "./format";

export const CLASS_LABEL: Record<AssetClass, string> = {
  acoes: "Ações",
  fiis: "FIIs",
  etfs: "ETFs",
  bdrs: "BDRs",
  stocks: "Stocks",
  etfs_exterior: "ETFs exterior",
  reits: "REITs",
  renda_fixa: "Renda fixa",
  tesouro: "Tesouro Direto",
  fundos: "Fundos",
  cripto: "Cripto",
  caixa: "Saldo em conta",
  outros: "Outros",
};

/** O tom da classe do exterior, a partir da cor da parente daqui. */
const abroad = (base: string) => `color-mix(in oklab, ${base} 55%, var(--surface))`;

/**
 * Cor de cada classe nos gráficos (skill dataviz: a cor segue a classe, nunca a posição).
 * Sete cores da paleta categórica validada; o que passa disso vai para o cinza de "outros". A
 * classe do exterior usa um tom mais claro (escuro, no tema escuro) da parente daqui: Stocks e
 * Ações aparecem juntas nos gráficos em reais e precisam se distinguir.
 */
export const CLASS_COLOR: Record<AssetClass, string> = {
  acoes: "var(--cat-1)",
  stocks: abroad("var(--cat-1)"),
  fiis: "var(--cat-2)",
  reits: abroad("var(--cat-2)"),
  etfs: "var(--cat-3)",
  etfs_exterior: abroad("var(--cat-3)"),
  bdrs: "var(--cat-4)",
  renda_fixa: "var(--cat-5)",
  tesouro: "var(--cat-6)",
  fundos: "var(--cat-7)",
  cripto: "var(--cat-other)",
  caixa: "var(--cat-other)",
  outros: "var(--cat-other)",
};

export const CLASSES_BY_CURRENCY: Record<CurrencyCode, AssetClass[]> = {
  BRL: [
    "acoes",
    "fiis",
    "etfs",
    "bdrs",
    "renda_fixa",
    "tesouro",
    "fundos",
    "cripto",
    "caixa",
    "outros",
  ],
  USD: ["stocks", "etfs_exterior", "reits", "renda_fixa", "cripto", "caixa", "outros"],
};

/** Classes oferecidas primeiro no cadastro de investimentos acompanhados pelo valor. */
export const VALUE_CLASSES: AssetClass[] = [
  "renda_fixa",
  "tesouro",
  "fundos",
  "cripto",
  "caixa",
  "outros",
];

/** Classes válidas para um investimento por valor na moeda (as sem código primeiro). */
export function holdingClasses(currency: CurrencyCode): AssetClass[] {
  const allowed = CLASSES_BY_CURRENCY[currency];
  const first = VALUE_CLASSES.filter((c) => allowed.includes(c));
  return [...first, ...allowed.filter((c) => !first.includes(c))];
}

type TargetValues<K extends string = AssetClass> = Partial<Record<K, string>>;

const PERCENT = /^\d{1,3}(?:[.,]\d{1,2})?$/;

/** "12,5" → 1250 centésimos; inválido ou fora de 0–100 → null. */
export function percentToHundredths(text: string): number | null {
  const value = text.trim();
  if (!PERCENT.test(value)) return null;
  const [whole, fraction = ""] = value.replace(",", ".").split(".");
  const hundredths = Number(whole) * 100 + Number(fraction.padEnd(2, "0"));
  return hundredths <= 10000 ? hundredths : null;
}

/** Metas preenchidas (vazio ou zero = sem meta) no formato da API ("12.50"). */
export function targetsPayload<K extends string>(values: TargetValues<K>): TargetValues<K> {
  const payload: TargetValues<K> = {};
  for (const [key, text] of Object.entries(values) as [K, string][]) {
    const hundredths = text.trim() === "" ? null : percentToHundredths(text);
    if (hundredths === null || hundredths === 0) continue;
    const whole = Math.floor(hundredths / 100);
    const cents = String(hundredths % 100).padStart(2, "0");
    payload[key] = `${whole}.${cents}`;
  }
  return payload;
}

/** Mensagem de erro das metas, ou null quando estão prontas para salvar. */
export function targetsError<K extends string>(values: TargetValues<K>): string | null {
  let total = 0;
  let filled = 0;
  for (const text of Object.values(values) as (string | undefined)[]) {
    if (!text || text.trim() === "") continue;
    const hundredths = percentToHundredths(text);
    if (hundredths === null) return "Use números de 0 a 100, com até duas casas.";
    total += hundredths;
    filled += 1;
  }
  if (filled === 0 || total === 10000) return null;
  const diff = formatHundredths(Math.abs(10000 - total));
  return total < 10000 ? `Faltam ${diff}% para 100%.` : `Passou ${diff}% de 100%.`;
}

/** 1050 → "10,5"; 1005 → "10,05"; 1000 → "10" (o formato do campo de meta). */
export function formatHundredths(value: number): string {
  const whole = Math.floor(value / 100);
  const rest = value % 100;
  if (rest === 0) return String(whole);
  return `${whole},${String(rest).padStart(2, "0").replace(/0$/, "")}`;
}

// Sem literais BigInt (como 0n): o alvo do TypeScript do projeto é anterior ao ES2020.
const NO_WEIGHT = BigInt(0);
const FULL = BigInt(10000);

/**
 * Reparte 100% (10000 centésimos) em partes proporcionais aos pesos, que não são negativos.
 * Cada parte sai arredondada para baixo e os centésimos que sobram vão, um a um, aos maiores
 * restos (empate fica com quem vem primeiro), então a soma dá sempre exatamente 10000.
 * Sem nenhum peso positivo não há o que repartir: `null`.
 */
export function splitHundredths(weights: bigint[]): number[] | null {
  const clean = weights.map((weight) => (weight > NO_WEIGHT ? weight : NO_WEIGHT));
  const total = clean.reduce((sum, weight) => sum + weight, NO_WEIGHT);
  if (total === NO_WEIGHT) return null;
  const shares = clean.map((weight) => Number((weight * FULL) / total));
  const remainders = clean.map((weight) => (weight * FULL) % total);
  const leftover = 10000 - shares.reduce((sum, share) => sum + share, 0);
  const byRemainder = remainders
    .map((remainder, index) => ({ remainder, index }))
    .sort((a, b) =>
      a.remainder === b.remainder ? a.index - b.index : a.remainder > b.remainder ? -1 : 1,
    );
  for (const { index } of byRemainder.slice(0, leftover)) shares[index] = (shares[index] ?? 0) + 1;
  return shares;
}
