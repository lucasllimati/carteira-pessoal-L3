/** Acerto com a pessoa: quanto uma entrada paga de cada item marcado. Só texto decimal. */
import type { Receivable, SettleItem } from "./api";
import { fromCents, subtractMoney, sumMoney, toCents } from "./decimal";

const ZERO = BigInt(0);

/** O que um Pix pode pagar junto: em reais, e não o que se repete todo mês. */
export const payable = (items: Receivable[]): Receivable[] =>
  items
    .filter((item) => item.currency === "BRL" && !item.monthly)
    .sort((a, b) => a.since.localeCompare(b.since));

export const itemKey = (item: Receivable) => item.id ?? item.expense?.id ?? "";

/** Quanto valem as parcelas que ainda vêm; `null` se não dá para pagar a compra toda. */
export function comingInstallments(item: Receivable): string | null {
  const parcel = item.expense?.installment;
  if (!item.id || !item.expense || !parcel || parcel.number >= parcel.total) return null;
  const each = subtractMoney(item.expense.amount.replace("-", ""), item.expense.own_share ?? "0");
  return fromCents(toCents(each) * BigInt(parcel.total - parcel.number));
}

export type Settlement = {
  lines: { key: string; pays: string; ahead: string }[];
  /** Os itens que recebem algo, na ordem, prontos para mandar. */
  items: SettleItem[];
  wanted: string;
  used: string;
  left: string;
  missing: string;
};

/** Paga na ordem da lista, primeiro o que já venceu e depois as parcelas adiantadas. */
export function settlement(
  items: Receivable[],
  marked: ReadonlySet<string>,
  whole: ReadonlySet<string>,
  available: string,
): Settlement {
  let left = toCents(available);
  const take = (value: string) => {
    const wanted = toCents(value);
    const got = wanted < left ? wanted : left;
    left -= got;
    return fromCents(got);
  };
  const chosen = items.filter((item) => marked.has(itemKey(item)));
  const isWhole = (item: Receivable) =>
    whole.has(itemKey(item)) && comingInstallments(item) !== null;
  const now = chosen.map((item) => take(item.amount));
  const ahead = chosen.map((item) =>
    isWhole(item) ? take(comingInstallments(item) ?? "0.00") : "0.00",
  );
  const wanted = sumMoney(
    chosen.flatMap((item) => [
      item.amount,
      isWhole(item) ? (comingInstallments(item) ?? "0.00") : "0.00",
    ]),
  );
  const used = sumMoney([...now, ...ahead]);
  return {
    lines: chosen.map((item, i) => ({ key: itemKey(item), pays: now[i], ahead: ahead[i] })),
    items: chosen.flatMap((item, i) =>
      toCents(now[i]) > ZERO
        ? [
            {
              receivable_id: item.id,
              expense_id: item.id ? null : (item.expense?.id ?? null),
              amount: now[i],
              whole: isWhole(item),
            },
          ]
        : [],
    ),
    wanted,
    used,
    left: fromCents(left),
    missing: subtractMoney(wanted, used),
  };
}

/** Os nomes de quem deve, sem repetir. */
export const debtors = (items: Receivable[]): string[] =>
  [...new Map(items.flatMap((i) => (i.who ? [[i.who.toLowerCase(), i.who]] : []))).values()].sort(
    (a, b) => a.localeCompare(b, "pt-BR"),
  );
