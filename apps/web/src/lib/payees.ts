/** Para quem foi o dinheiro: os gastos somados por loja ou pessoa. */
import type { FinanceTransaction } from "./api";
import { progressPercent, sumMoney, toCents } from "./decimal";
import { entryName } from "./entry-name";
import type { CurrencyCode } from "./format";
import { ownOf } from "./reconcile";

export type Payee = {
  key: string;
  name: string;
  currency: CurrencyCode;
  total: string;
  count: number;
  /** Largura da barra contra o maior da mesma moeda. */
  width: number;
};

/** "MERCADO X 12/03" e "MERCADO X 15/04" são o mesmo lugar. */
const placeOf = (name: string) =>
  name
    .replace(/\s*[-*]?\s*\d[\d/.*-]*$/u, "")
    .trim()
    .toLocaleLowerCase("pt-BR");

/**
 * Do maior para o menor em cada moeda, só o que é gasto da pessoa: fora transferências,
 * categorias fora dos totais e a parte dos outros. Usa o texto do banco, não o nome que a
 * pessoa deu: o "Aspirador" continua sendo compra na loja.
 */
export function payees(items: FinanceTransaction[], outside: ReadonlySet<string>): Payee[] {
  const groups = new Map<string, { name: string; currency: CurrencyCode; values: string[] }>();
  for (const item of items) {
    if (!item.amount.startsWith("-") || item.transfer_id !== null) continue;
    if (item.category_id !== null && outside.has(item.category_id)) continue;
    const own = ownOf(item);
    if (toCents(own) <= BigInt(0)) continue;
    const { name } = entryName(item.description);
    const key = `${item.currency}|${placeOf(name) || name}`;
    const group = groups.get(key) ?? { name, currency: item.currency, values: [] };
    group.values.push(own);
    groups.set(key, group);
  }
  const rows = [...groups].map(([key, group]) => ({
    key,
    name: group.name,
    currency: group.currency,
    total: sumMoney(group.values),
    count: group.values.length,
  }));
  rows.sort(
    (a, b) =>
      a.currency.localeCompare(b.currency) ||
      Number(toCents(b.total) - toCents(a.total)) ||
      a.name.localeCompare(b.name, "pt-BR"),
  );
  return rows.map((row) => ({
    ...row,
    width: progressPercent(row.total, rows.find((r) => r.currency === row.currency)?.total ?? "0"),
  }));
}
