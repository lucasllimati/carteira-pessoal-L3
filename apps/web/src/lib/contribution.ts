/**
 * Com um valor em mãos, o que comprar para avançar nas metas ou no número mágico: primeiro
 * completa o que sai mais barato (o maior número de objetivos fechados), depois compra o
 * que couber dos seguintes. Unidades inteiras; contas em `BigInt`, nunca em `number`.
 * É aritmética sobre os critérios da própria pessoa, não recomendação.
 */
import type { MagicAsset, MagicBasisKey } from "./api";
import { fromCents, toCents } from "./decimal";

export type ContributionTarget = "goal" | "magic";

export type ContributionItem = {
  ticker: string;
  price: string;
  priceSource: MagicAsset["price_source"];
  units: string;
  cost: string;
  completes: boolean;
  remainingUnits: string;
  /** Quanto as unidades compradas renderiam por período; `null` sem rendimento na base. */
  extraIncome: string | null;
};

export type ContributionPlan = {
  items: ContributionItem[];
  /** Objetivos ainda abertos e com preço, caibam ou não no valor. */
  targets: number;
  completed: number;
  spent: string;
  leftover: string;
  extraIncome: string;
};

type Scaled = { value: bigint; scale: bigint };
type Candidate = { asset: MagicAsset; price: Scaled; needed: bigint };

const DECIMAL = /^(\d+)(?:\.(\d+))?$/;
const ZERO = BigInt(0);
const ONE = BigInt(1);
const HUNDRED = BigInt(100);

function scaled(text: string): Scaled | null {
  const match = DECIMAL.exec(text);
  if (!match) return null;
  const [, whole, fraction = ""] = match;
  return { value: BigInt(whole + fraction), scale: BigInt(10) ** BigInt(fraction.length) };
}

const ceilDivide = (a: bigint, b: bigint) => (a + b - ONE) / b;

/** Custo em centavos, para cima: o plano nunca passa do valor informado. */
const costOf = (price: Scaled, units: bigint) =>
  ceilDivide(price.value * units * HUNDRED, price.scale);

function incomeCents(perUnit: Scaled, units: bigint): bigint {
  const numerator = perUnit.value * units * HUNDRED;
  const quotient = numerator / perUnit.scale;
  const twice = (numerator % perUnit.scale) * BigInt(2);
  const up = twice > perUnit.scale || (twice === perUnit.scale && quotient % BigInt(2) === ONE);
  return up ? quotient + ONE : quotient;
}

function missingUnits(
  asset: MagicAsset,
  target: ContributionTarget,
  basis: MagicBasisKey,
): string | null {
  if (target === "magic") return asset.bases[basis]?.missing_quantity ?? null;
  return asset.goal && !asset.goal.done ? asset.goal.missing_quantity : null;
}

function candidate(
  asset: MagicAsset,
  target: ContributionTarget,
  basis: MagicBasisKey,
): Candidate | null {
  const missing = scaled(missingUnits(asset, target, basis) ?? "");
  const price = asset.price === null ? null : scaled(asset.price);
  if (!missing || !price || price.value === ZERO || missing.value === ZERO) return null;
  return { asset, price, needed: ceilDivide(missing.value, missing.scale) };
}

export function planContribution(
  assets: MagicAsset[],
  options: { target: ContributionTarget; basis: MagicBasisKey; amount: string },
): ContributionPlan {
  const candidates = assets
    .flatMap((asset) => candidate(asset, options.target, options.basis) ?? [])
    .sort((a, b) => {
      const gap = costOf(a.price, a.needed) - costOf(b.price, b.needed);
      if (gap !== ZERO) return gap < ZERO ? -1 : 1;
      return a.asset.ticker.localeCompare(b.asset.ticker);
    });
  let left = toCents(options.amount);
  let income = ZERO;
  let completed = 0;
  const items: ContributionItem[] = [];
  for (const { asset, price, needed } of candidates) {
    const affordable = (left * price.scale) / (price.value * HUNDRED);
    const units = affordable < needed ? affordable : needed;
    if (units <= ZERO) continue;
    const cost = costOf(price, units);
    const perUnit = scaled(asset.bases[options.basis]?.income_per_unit ?? "");
    const extra = perUnit && perUnit.value > ZERO ? incomeCents(perUnit, units) : null;
    left -= cost;
    income += extra ?? ZERO;
    if (units === needed) completed += 1;
    items.push({
      ticker: asset.ticker,
      price: asset.price as string,
      priceSource: asset.price_source,
      units: units.toString(),
      cost: fromCents(cost),
      completes: units === needed,
      remainingUnits: (needed - units).toString(),
      extraIncome: extra === null ? null : fromCents(extra),
    });
  }
  return {
    items,
    targets: candidates.length,
    completed,
    spent: fromCents(toCents(options.amount) - left),
    leftover: fromCents(left),
    extraIncome: fromCents(income),
  };
}
