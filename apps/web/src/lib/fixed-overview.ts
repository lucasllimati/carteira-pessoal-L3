/** Renda fixa num olhar só: onde está o dinheiro, quanto rende e o que vem em 12 meses. */
import type { Holding } from "./api";
import { classNameOf } from "./class-key";
import { fromCents, percentOf, sumMoney, toCents } from "./decimal";
import { shiftMonth } from "./finance";
import { toChartNumber } from "./format";
import { indexOf, LADDER_INDEX_LABEL, LADDER_LABEL, ladderKey } from "./maturity-ladder";

/** Na ordem das cores: a cor é do tipo, não da posição na lista. */
export const FIXED_TYPES = [
  "Caixinhas",
  "CDB e RDB",
  "LCI, LCA e isentos",
  "Tesouro Direto",
  "Outra renda fixa",
  "Fundos e previdência",
  "Outros",
] as const;
export type FixedType = (typeof FIXED_TYPES)[number];

/** Pelo cadastro; na renda fixa sem o imposto informado, pelo nome que a pessoa deu. */
export function typeOf(holding: Holding): FixedType {
  if (holding.is_box) return "Caixinhas";
  if (holding.treasury || holding.asset_class === "tesouro") return "Tesouro Direto";
  if (holding.asset_class === "fundos") return "Fundos e previdência";
  if (holding.asset_class !== "renda_fixa") return "Outros";
  const name = `${holding.name} ${holding.rate_label ?? ""}`;
  if (/\b(LCI|LCA|CRI|CRA|LIG)\b/i.test(name)) return "LCI, LCA e isentos";
  if (/\b(CDB|RDB)\b/i.test(name)) return "CDB e RDB";
  if (holding.tax_regime === "exempt" || holding.tax_regime === "flat") return "LCI, LCA e isentos";
  return "Outra renda fixa";
}

export type GroupBy = "type" | "bank" | "index" | "when";
export type FixedGroup = {
  key: string;
  label: string;
  total: string;
  /** 0 a 100, duas casas. */
  percent: number;
  items: Holding[];
};

/** Só o que está aberto, em reais e com saldo: real e dólar nunca se somam. */
export const counted = (holdings: Holding[]) =>
  holdings.filter((h) => !h.closed && h.currency === "BRL" && toCents(h.current_value) > BigInt(0));

const bigger = (a: { total: string }, b: { total: string }) =>
  toCents(a.total) < toCents(b.total) ? 1 : -1;

export function fixedGroups(holdings: Holding[], by: GroupBy, today: string): FixedGroup[] {
  const open = counted(holdings);
  const whole = sumMoney(open.map((h) => h.current_value));
  const labelOf = (h: Holding): string => {
    if (by === "type") {
      const type = typeOf(h);
      return type === "Outros" ? classNameOf(h) : type;
    }
    if (by === "bank") return h.institution?.trim() || "Sem banco informado";
    return by === "index"
      ? LADDER_INDEX_LABEL[indexOf(h)]
      : LADDER_LABEL[ladderKey(h.maturity_date, today)];
  };
  const groups = new Map<string, FixedGroup>();
  for (const holding of open) {
    const label = labelOf(holding);
    const key = label.toLowerCase();
    const group = groups.get(key) ?? { key, label, total: "0.00", percent: 0, items: [] };
    group.items.push(holding);
    groups.set(key, group);
  }
  return [...groups.values()]
    .map((group) => {
      const total = sumMoney(group.items.map((h) => h.current_value));
      const items = [...group.items].sort((a, b) =>
        toCents(a.current_value) < toCents(b.current_value) ? 1 : -1,
      );
      return { ...group, items, total, percent: Number(percentOf(total, whole, 2) ?? "0") };
    })
    .sort(bigger);
}

/** O que a taxa soma no mês `n` (1 = o próximo), em centavos. Estimativa, antes do imposto. */
function gain(holding: Holding, n: number): bigint {
  const annual = toChartNumber(holding.projection?.annual_pct ?? "0") / 100;
  const grown = (months: number) => (1 + annual) ** (months / 12);
  const value = Number(toCents(holding.current_value));
  return BigInt(Math.round(value * (grown(n) - grown(n - 1))));
}

export type YieldRow = { holding: Holding; annual: string; month: string };

/** Do que mais rende para o que menos rende; `missing` são os sem taxa no cadastro. */
export function yieldRows(holdings: Holding[]): { rows: YieldRow[]; missing: Holding[] } {
  const open = counted(holdings);
  const rows = open.flatMap((holding) => {
    const annual = holding.projection?.annual_pct;
    return annual ? [{ holding, annual, month: fromCents(gain(holding, 1)) }] : [];
  });
  return {
    rows: rows.sort((a, b) => toChartNumber(b.annual) - toChartNumber(a.annual)),
    missing: open.filter((h) => !h.projection?.annual_pct),
  };
}

export type MonthGain = { month: string; total: string; parts: string[] };

/** Os próximos 12 meses, por tipo. O que vence para de render no mês do vencimento. */
export function nextGains(
  holdings: Holding[],
  today: string,
): { types: FixedType[]; months: MonthGain[]; total: string } {
  const rated = yieldRows(holdings).rows.map((row) => row.holding);
  const types = FIXED_TYPES.filter((type) => rated.some((h) => typeOf(h) === type));
  const months = Array.from({ length: 12 }, (_, i): MonthGain => {
    const month = shiftMonth(today.slice(0, 7), i + 1);
    const alive = rated.filter((h) => !h.maturity_date || h.maturity_date.slice(0, 7) >= month);
    const parts = types.map((type) =>
      fromCents(
        alive.filter((h) => typeOf(h) === type).reduce((sum, h) => sum + gain(h, i + 1), BigInt(0)),
      ),
    );
    return { month, parts, total: sumMoney(parts) };
  });
  return { types, months, total: sumMoney(months.map((m) => m.total)) };
}
