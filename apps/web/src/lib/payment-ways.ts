/** Por onde saiu o dinheiro do mês: formas de pagamento, cada conta ou cartão, e o investido. */
import type { FinanceAccount, PaidWith, PaymentWay, PaymentWays, WayEntry } from "./api";
import { subtractMoney, sumMoney, toCents } from "./decimal";
import { institutionLabel } from "./finance";

export const WAY_LABELS: Record<PaymentWay, string> = {
  card: "Cartão de crédito",
  pix: "Pix",
  transfer: "Transferência",
  boleto: "Boleto",
  debit: "Cartão de débito",
  cash: "Dinheiro e saques",
  fee: "Tarifa, imposto ou juros",
  other: "O banco não diz como",
};

/** Volta à forma que o texto do banco conta. */
export const AUTO_WAY = "auto";
const CHOICES: PaidWith[] = ["pix", "boleto", "transfer", "debit", "cash", "fee"];
export const WAY_CHOICES = CHOICES.map((value) => ({ value, label: WAY_LABELS[value] }));

export type WayAccount = {
  id: string;
  name: string;
  bank: string;
  total: string;
  count: number;
  /** Só no cartão: quanto foi à vista e quanto é parcela. */
  atOnce: string;
  installments: string;
  entries: WayEntry[];
};
export type WayGroup = { way: PaymentWay; label: string; total: string; accounts: WayAccount[] };
export type SavedGroup = { id: string; name: string; saved: string; returned: string };

const bigger = (a: string, b: string) => {
  const [x, y] = [toCents(a), toCents(b)];
  return x === y ? 0 : x > y ? -1 : 1;
};

export function waysOf(data: PaymentWays, accounts: readonly FinanceAccount[]) {
  const known = new Map(accounts.map((a) => [a.id, a]));
  const groups: WayGroup[] = [...new Set(data.spent.map((row) => row.way))].map((way) => {
    const rows = data.spent.filter((row) => row.way === way);
    return {
      way,
      label: WAY_LABELS[way],
      total: sumMoney(rows.map((row) => row.total)),
      accounts: rows
        .map((row) => {
          const account = known.get(row.account_id);
          return {
            id: row.account_id,
            name: account?.name ?? "Conta apagada",
            bank: account ? institutionLabel(account.institution) : "",
            total: row.total,
            count: row.count,
            atOnce: subtractMoney(row.total, row.installments),
            installments: row.installments,
            entries: row.entries,
          };
        })
        .sort((a, b) => bigger(a.total, b.total)),
    };
  });
  return {
    total: sumMoney(data.spent.map((row) => row.total)),
    groups: groups.sort((a, b) => bigger(a.total, b.total)),
  };
}

/** O que foi investido ou guardado e o que voltou, por categoria. */
export function savedOf(data: PaymentWays, categories: readonly { id: string; name: string }[]) {
  const names = new Map(categories.map((c) => [c.id, c.name]));
  const groups: SavedGroup[] = [...new Set(data.saved.map((row) => row.category_id))].map((id) => {
    const rows = data.saved.filter((row) => row.category_id === id);
    return {
      id,
      name: names.get(id) ?? "Categoria apagada",
      saved: sumMoney(rows.map((row) => row.saved)),
      returned: sumMoney(rows.map((row) => row.returned)),
    };
  });
  return {
    saved: sumMoney(groups.map((g) => g.saved)),
    returned: sumMoney(groups.map((g) => g.returned)),
    groups: groups.sort((a, b) => bigger(a.saved, b.saved)),
  };
}
