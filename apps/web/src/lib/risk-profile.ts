/**
 * Perfil de risco: três pontos de partida para os limites de concentração. Escolher um
 * perfil só preenche os limites da pessoa (`/allocation/limits`); o perfil em si não é
 * guardado: a tela o reconhece pelos limites em uso.
 *
 * Os números são uma escolha deste projeto, não uma regra do mercado nem um questionário
 * de perfil de investidor. O limite por classe vale também para a renda fixa: por isso o
 * conservador aceita mais em uma só classe do que o moderado.
 */
import { compareDecimal } from "./analysis";
import type { ClassSlice } from "./api";
import { type ClassKey, classKey, classNameOf } from "./class-key";
import type { Limits } from "./concentration";
import type { CurrencyCode } from "./format";

export type RiskProfile = "conservador" | "moderado" | "arrojado";

export const RISK_PROFILES: {
  key: RiskProfile;
  label: string;
  hint: string;
  limits: { asset: string; class: string };
}[] = [
  {
    key: "conservador",
    label: "Conservador",
    hint: "Pouco em cada ativo. A classe tem folga porque a renda fixa costuma ser a maior parte.",
    limits: { asset: "5", class: "70" },
  },
  {
    key: "moderado",
    label: "Moderado",
    hint: "Avisa quando uma classe passa da metade da carteira.",
    limits: { asset: "10", class: "50" },
  },
  {
    key: "arrojado",
    label: "Arrojado",
    hint: "Aceita apostas maiores em um ativo e em uma classe, como ações.",
    limits: { asset: "20", class: "60" },
  },
];

const same = (a: string | null, b: string) => a !== null && compareDecimal(a, b) === 0;

/** O perfil cujos dois limites são os que estão em uso, ou `null`. */
export function matchingProfile(limits: Limits): RiskProfile | null {
  return (
    RISK_PROFILES.find(
      (p) => same(limits.asset, p.limits.asset) && same(limits.class, p.limits.class),
    )?.key ?? null
  );
}

/** Classes com meta maior que o limite por classe: seguir a meta passaria do limite. */
export function targetsAboveLimit(
  classes: ClassSlice[],
  currency: CurrencyCode,
  limit: string | null,
): { key: ClassKey; name: string; target: string }[] {
  if (limit === null) return [];
  return classes.flatMap((c) =>
    c.currency === currency && c.target_pct !== null && compareDecimal(c.target_pct, limit) > 0
      ? [{ key: classKey(c), name: classNameOf(c), target: c.target_pct }]
      : [],
  );
}
