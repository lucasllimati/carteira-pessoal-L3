/**
 * Onde está o dinheiro: o que há em cada instituição, somando contas e investimentos em
 * reais (cartões e saldos negativos ficam de fora; o que é dívida não é "onde guardar").
 * Contas em centavos (`decimal.ts`). Não diz nada sobre garantia: para isso há o FGC.
 */
import type { Holding } from "./api";
import { fromCents, percentOf, toCents } from "./decimal";
import { institutionLabel } from "./finance";

type AccountLike = {
  institution: string;
  kind: string;
  balance: string;
  currency: string;
  archived: boolean;
};

export type InstitutionPart = { label: string; value: string };
export type InstitutionRow = {
  name: string;
  total: string;
  /** % do total em reais com uma casa; `null` sem total. */
  share: string | null;
  parts: InstitutionPart[];
};

export const NO_INSTITUTION = "Sem instituição informada";
const ZERO = BigInt(0);

const fold = (text: string) =>
  text
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .trim();

export function byInstitution(holdings: Holding[], accounts: AccountLike[]): InstitutionRow[] {
  const groups = new Map<string, { name: string; parts: InstitutionPart[]; total: bigint }>();
  const add = (rawName: string, label: string, value: string) => {
    const cents = toCents(value);
    if (cents <= ZERO) return;
    const name = rawName.trim() === "" ? NO_INSTITUTION : rawName.trim();
    const key = fold(name);
    const group = groups.get(key) ?? { name, parts: [], total: ZERO };
    group.parts.push({ label, value });
    group.total += cents;
    groups.set(key, group);
  };
  for (const h of holdings) {
    if (!h.closed && h.currency === "BRL") add(h.institution ?? "", h.name, h.current_value);
  }
  for (const a of accounts) {
    if (!a.archived && a.currency === "BRL" && a.kind !== "credit_card") {
      add(institutionLabel(a.institution), "Conta", a.balance);
    }
  }
  const all = [...groups.values()].reduce((sum, g) => sum + g.total, ZERO);
  const grand = fromCents(all);
  return [...groups.values()]
    .sort((a, b) => (a.total === b.total ? 0 : a.total > b.total ? -1 : 1))
    .map((g) => ({
      name: g.name,
      total: fromCents(g.total),
      share: percentOf(fromCents(g.total), grand),
      parts: g.parts,
    }));
}
