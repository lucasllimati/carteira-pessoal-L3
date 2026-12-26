/** "Folha para a família": onde está cada conta e investimento, para imprimir. Sem senhas. */
import type { FinanceAccount, Holding, Loan, Position } from "./api";
import { classNameOf } from "./class-key";
import { institutionLabel } from "./finance";
import { formatDate, formatMoney } from "./format";

export type SheetRow = { name: string; detail: string; value: string };
export type SheetPlace = { place: string; rows: SheetRow[] };

const UNKNOWN = "Não informado";
const ACCOUNT_KIND: Record<FinanceAccount["kind"], string> = {
  checking: "Conta corrente",
  savings: "Poupança",
  cash: "Dinheiro",
  credit_card: "Cartão de crédito",
};

/** Junta pelo lugar, em ordem alfabética; o que não tem lugar informado fica no fim. */
function byPlace(items: readonly (SheetRow & { place: string | null })[]): SheetPlace[] {
  const places = new Map<string, SheetRow[]>();
  for (const { place, ...row } of items) {
    const key = place?.trim() || UNKNOWN;
    places.set(key, [...(places.get(key) ?? []), row]);
  }
  return [...places]
    .map(([place, rows]) => ({ place, rows }))
    .sort(
      (a, b) =>
        Number(a.place === UNKNOWN) - Number(b.place === UNKNOWN) || a.place.localeCompare(b.place),
    );
}

export const accountPlaces = (accounts: readonly FinanceAccount[], hidden: boolean) =>
  byPlace(
    accounts
      .filter((a) => !a.archived)
      .map((a) => ({
        place: a.kind === "cash" ? "Em mãos" : institutionLabel(a.institution),
        name: a.name,
        detail: a.last4 ? `${ACCOUNT_KIND[a.kind]}, final ${a.last4}` : ACCOUNT_KIND[a.kind],
        value: formatMoney(a.balance, a.currency, hidden),
      })),
  );

/** Um ativo em duas corretoras aparece nas duas, com a parte de cada uma. */
export const positionPlaces = (positions: readonly Position[], hidden: boolean) =>
  byPlace(
    positions.flatMap((p) => {
      const split = p.broker_split?.length ? p.broker_split : [{ broker: null, pct: "100" }];
      return split.map(({ broker, pct }) => ({
        place: broker,
        name: p.ticker,
        detail:
          split.length > 1
            ? `${classNameOf(p)}, ${pct.replace(".", ",")}% do total`
            : classNameOf(p),
        value: formatMoney(p.market_value ?? p.total_cost, p.currency, hidden),
      }));
    }),
  );

export const holdingPlaces = (holdings: readonly Holding[], hidden: boolean) =>
  byPlace(
    holdings
      .filter((h) => !h.closed)
      .map((h) => ({
        place: h.institution,
        name: h.name,
        detail: h.maturity_date
          ? `${classNameOf(h)}, vence em ${formatDate(h.maturity_date)}`
          : classNameOf(h),
        value: formatMoney(h.current_value, h.currency, hidden),
      })),
  );

export const loanRows = (loans: readonly Loan[], hidden: boolean): SheetRow[] =>
  loans
    .filter((loan) => loan.next_due !== null)
    .map((loan) => ({
      name: loan.name,
      detail: `Última parcela em ${formatDate(loan.last_due)}`,
      value: formatMoney(loan.balance, "BRL", hidden),
    }));
