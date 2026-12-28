/**
 * O investimento que venceu e o dinheiro que caiu na conta: quais ainda esperam o registro do
 * resgate e que entrada do extrato parece ser a de cada um. Nada é gravado aqui: a pessoa confirma.
 */
import { addDays } from "./agenda";
import type { FinanceTransaction, Holding, HoldingDetail } from "./api";
import { subtractMoney, toCents } from "./decimal";
import { formatDate } from "./format";

/** O dinheiro pode cair um dia antes (feriado no app) e até dez depois do vencimento. */
const BEFORE_DAYS = 1;
const AFTER_DAYS = 10;
/** Mais velho que isto, o extrato não é procurado: a pessoa registra pelo valor. */
const LOOK_BACK_DAYS = 90;
/** Por quanto tempo o "para onde vai" fica à vista depois do vencimento. */
const RECENT_DAYS = 30;

const REDEMPTION = /resgat|vencim|\bcdb\b|\brdb\b|\blc[ia]\b|\bcr[ia]\b|tesouro|aplica|renda fixa/;
const plain = (text: string) => text.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();

type Matured = Holding & { maturity_date: string };

const isMatured = (h: Holding, today: string): h is Matured =>
  h.maturity_date !== null && h.maturity_date <= today;

export function maturedHoldings(holdings: readonly Holding[], today: string) {
  const all = holdings
    .filter((h): h is Matured => isMatured(h, today))
    .sort((a, b) => b.maturity_date.localeCompare(a.maturity_date));
  return {
    /** Venceram e continuam abertos. */
    waiting: all.filter((h) => !h.closed),
    /** Encerrados há pouco, em reais: o dinheiro talvez ainda espere um destino. */
    recent: all.filter(
      (h) => h.closed && h.currency === "BRL" && h.maturity_date >= addDays(today, -RECENT_DAYS),
    ),
  };
}

const windowOf = (h: Matured) => ({
  from: addDays(h.maturity_date, -BEFORE_DAYS),
  to: addDays(h.maturity_date, AFTER_DAYS),
});

/** Os meses do extrato que podem ter o dinheiro dos que esperam. */
export function monthsToSearch(waiting: readonly Matured[], today: string): string[] {
  const oldest = addDays(today, -LOOK_BACK_DAYS);
  const months = waiting
    .filter((h) => h.maturity_date >= oldest)
    .flatMap((h) => {
      const { from, to } = windowOf(h);
      return [from.slice(0, 7), (to < today ? to : today).slice(0, 7)];
    });
  return [...new Set(months)].sort();
}

/** O que deve cair: o líquido estimado ou, sem ele, o último valor conhecido. */
export function expectedValue(h: Holding): string {
  return h.projection?.net_today?.net ?? h.projection?.value_today ?? h.current_value;
}

const gap = (amount: string, expected: string) => {
  const diff = toCents(subtractMoney(amount, expected));
  return diff < BigInt(0) ? -diff : diff;
};

/** Perto o bastante: 5% para um texto qualquer, 30% quando o texto fala em resgate. */
function looksLike(h: Matured, tx: FinanceTransaction): boolean {
  const { from, to } = windowOf(h);
  if (tx.currency !== h.currency || tx.transfer_id !== null) return false;
  if (toCents(tx.amount) <= BigInt(0) || tx.posted_on < from || tx.posted_on > to) return false;
  const expected = expectedValue(h);
  const allowed = REDEMPTION.test(plain(tx.description)) ? 30 : 5;
  return gap(tx.amount, expected) * BigInt(100) <= toCents(expected) * BigInt(allowed);
}

/**
 * A entrada de cada investimento, sem repetir: do par mais parecido para o menos. O que já virou
 * o resgate de um encerrado (mesmo dia e valor) fica de fora.
 */
export function matchCredits(
  holdings: readonly Holding[],
  transactions: readonly FinanceTransaction[],
  today: string,
): Map<string, FinanceTransaction> {
  const taken = new Set<string>();
  for (const h of holdings) {
    if (!h.closed) continue;
    const mine = transactions.find(
      (tx) => !taken.has(tx.id) && tx.posted_on === h.as_of && tx.amount === h.withdrawals,
    );
    if (mine) taken.add(mine.id);
  }
  const pairs = maturedHoldings(holdings, today)
    .waiting.flatMap((h) =>
      transactions
        .filter((tx) => !taken.has(tx.id) && looksLike(h, tx))
        .map((tx) => ({ h, tx, gap: gap(tx.amount, expectedValue(h)) })),
    )
    .sort((a, b) => (a.gap < b.gap ? -1 : a.gap > b.gap ? 1 : 0));
  const found = new Map<string, FinanceTransaction>();
  for (const { h, tx } of pairs) {
    if (found.has(h.id) || taken.has(tx.id)) continue;
    found.set(h.id, tx);
    taken.add(tx.id);
  }
  return found;
}

/** Quanto saiu no encerramento: o saldo daquele dia ou o último resgate. */
export function redeemedAmount(entries: HoldingDetail["entries"]): string | null {
  const last = entries
    .filter(
      (e) => (e.kind === "balance" || e.kind === "withdrawal") && toCents(e.amount) > BigInt(0),
    )
    .sort((a, b) => a.entry_date.localeCompare(b.entry_date))
    .at(-1);
  return last?.amount ?? null;
}

export const maturedOn = (h: Matured) => `Venceu em ${formatDate(h.maturity_date)}`;
