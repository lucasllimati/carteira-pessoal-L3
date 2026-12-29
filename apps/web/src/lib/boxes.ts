/** Caixinhas (ADR 0053): o valor de hoje pela taxa e a conta com o total do banco. */
import { addDays } from "./agenda";
import type { BankBoxes, Holding, HoldingInput } from "./api";
import { subtractMoney, sumMoney, toCents } from "./decimal";
import { DECIMAL_HINT, parseDecimalInput, todayIso } from "./forms";

export const MAX_BOX_DESCRIPTION = 300;

export const boxesOf = (holdings: Holding[]) => holdings.filter((h) => h.is_box && !h.closed);

/** O que pode virar caixinha: o que a pessoa já acompanha em reais, pelo valor. */
export const canBeBox = (holdings: Holding[]) =>
  holdings.filter(
    (h) =>
      !h.is_box &&
      !h.closed &&
      !h.imported &&
      h.currency === "BRL" &&
      (h.asset_class === "renda_fixa" || h.asset_class === "caixa"),
  );

/** Hoje, pela taxa, desde o último saldo; sem projeção, o saldo informado. */
export const valueToday = (box: Holding) => box.projection?.value_today ?? box.current_value;

export const cdiOf = (box: Holding) => (box.indexer?.kind === "cdi" ? box.indexer.rate : null);
export const rateText = (rate: string | null) =>
  rate === null ? "sem taxa do CDI" : `${rate.replace(".", ",")}% do CDI`;

/** Quanto rendeu até hoje: o rendimento até o último saldo mais o que a taxa somou depois. */
export const yieldToday = (box: Holding) =>
  sumMoney([box.yield_amount, subtractMoney(valueToday(box), box.current_value)]);

/** Depois disto, o valor é mais estimativa do que saldo. */
export const STALE_DAYS = 30;
export const isStale = (box: Holding, today: string) =>
  box.as_of !== null && box.as_of < addDays(today, -STALE_DAYS);
export const staleBoxes = (holdings: Holding[], today: string) =>
  boxesOf(holdings).filter((box) => isStale(box, today));

/** Sem banco no cadastro, vale como do Nubank. "BTG" e "BTG Pactual" são o mesmo. */
function inBank(box: Holding, bank: string) {
  const mine = box.institution?.trim().toLowerCase() || "nubank";
  const other = bank.toLowerCase();
  return mine === other || other.startsWith(`${mine} `) || mine.startsWith(`${other} `);
}

export type BoxGroup = { institution: string; total: string; boxes: Holding[] };

/** As caixinhas por banco, do que tem mais para o que tem menos. */
export function groupBoxes(boxes: Holding[]): BoxGroup[] {
  const groups = new Map<string, Holding[]>();
  const names = new Map<string, string>();
  for (const box of boxes) {
    const name = box.institution?.trim() || "Sem banco";
    const key = name.toLowerCase();
    names.set(key, names.get(key) ?? name);
    groups.set(key, [...(groups.get(key) ?? []), box]);
  }
  return [...groups]
    .map(([key, list]) => ({
      institution: names.get(key) ?? key,
      total: sumMoney(list.map(valueToday)),
      boxes: list,
    }))
    .sort((a, b) => Number(toCents(b.total) - toCents(a.total)));
}

export type RateCheck = {
  bank: BankBoxes;
  boxes: Holding[];
  mine: string;
  /** Banco menos app, em valores brutos: positivo = falta no app. */
  gap: string;
  matches: boolean;
};

/** Centavos de diferença são do arredondamento da estimativa. */
const CLOSE = BigInt(100);

/** Cada taxa do banco contra as caixinhas do mesmo banco e taxa. */
export function checkRates(boxes: Holding[], bank: BankBoxes[]): RateCheck[] {
  return bank.map((group) => {
    const same = boxes.filter((box) => inBank(box, group.bank) && cdiOf(box) === group.cdi_pct);
    const mine = sumMoney(same.map(valueToday));
    const gap = subtractMoney(group.gross, mine);
    const cents = toCents(gap);
    return { bank: group, boxes: same, mine, gap, matches: cents <= CLOSE && cents >= -CLOSE };
  });
}

/** O dia da leitura em São Paulo (AAAA-MM-DD). */
export const seenOn = (bank: Pick<BankBoxes, "seen_at">) =>
  new Intl.DateTimeFormat("sv-SE", { timeZone: "America/Sao_Paulo" }).format(
    new Date(bank.seen_at),
  );

export type BoxDraft = {
  name: string;
  institution: string;
  description: string;
  rate: string;
  balance: string;
  is_emergency_reserve: boolean;
};

export function draftOfBox(box: Holding | null): BoxDraft {
  return {
    name: box?.name ?? "",
    institution: box?.institution ?? "Nubank",
    description: box?.description ?? "",
    rate: (box ? cdiOf(box) : "100")?.replace(".", ",") ?? "",
    balance: "",
    is_emergency_reserve: box?.is_emergency_reserve ?? false,
  };
}

/** Uma nova a partir do que o banco mostra e ainda não está em nenhuma. */
export const draftFromBank = (check: RateCheck): Partial<BoxDraft> => ({
  institution: check.bank.bank,
  rate: check.bank.cdi_pct?.replace(".", ",") ?? "",
  balance: check.gap.replace(".", ","),
});

/** O pedido, ou a frase do que falta. O que a caixinha já tinha a mais (vencimento) fica. */
export function readBox(draft: BoxDraft, box: Holding | null): HoldingInput | string {
  const name = draft.name.trim();
  if (!name) return "Dê um nome à caixinha.";
  const rate = parseDecimalInput(draft.rate, 4);
  if (rate === null || toCents(rate) <= BigInt(0) || toCents(rate) > BigInt(30000))
    return "Diga quanto do CDI ela rende, até 300 (100 é o comum).";
  const input: HoldingInput = {
    name,
    asset_class: "renda_fixa",
    custom_class_id: box?.asset_class === "renda_fixa" ? (box.custom_class?.id ?? null) : null,
    currency: "BRL",
    institution: draft.institution.trim() || null,
    is_emergency_reserve: draft.is_emergency_reserve,
    maturity_date: box?.maturity_date ?? null,
    rate_label: box?.rate_label ?? null,
    indexer: { kind: "cdi", rate },
    tax_regime: box?.tax_regime ?? "regressive",
    is_box: true,
    description: draft.description.trim(),
  };
  if (box) return input;
  const amount = parseDecimalInput(draft.balance, 2);
  if (amount === null || toCents(amount) <= BigInt(0))
    return `Diga quanto há nela hoje (${DECIMAL_HINT}).`;
  // Depósito, e não saldo: no mesmo dia ele vem antes de tudo, e atualizar hoje mesmo não vira
  // rendimento.
  return { ...input, first_entry: { entry_date: todayIso(), kind: "deposit", amount } };
}

/** Uma caixinha nova na divisão, como a pessoa digita. */
export type BoxPart = { name: string; amount: string };
export const MAX_PARTS = 20;

/** O que sobra na original, ou null se algum valor não dá para ler. */
export function restOf(total: string, parts: BoxPart[]): string | null {
  const whole = parseDecimalInput(total, 2);
  const amounts = parts
    .filter((part) => part.amount.trim())
    .map((part) => parseDecimalInput(part.amount, 2));
  if (whole === null || amounts.includes(null)) return null;
  return subtractMoney(whole, sumMoney(amounts as string[]));
}

/** O pedido de divisão, ou a frase do que falta. Linha toda vazia não conta. */
export function readSplit(total: string, parts: BoxPart[]) {
  const whole = parseDecimalInput(total, 2);
  if (whole === null || toCents(whole) <= BigInt(0))
    return `Diga quanto há nela hoje (${DECIMAL_HINT}).`;
  const found: BoxPart[] = [];
  for (const part of parts) {
    const name = part.name.trim();
    if (!name && !part.amount.trim()) continue;
    if (!name) return "Dê um nome a cada caixinha.";
    const amount = parseDecimalInput(part.amount, 2);
    if (amount === null || toCents(amount) <= BigInt(0))
      return `Diga quanto vai para ${name} (${DECIMAL_HINT}).`;
    found.push({ name, amount });
  }
  if (found.length === 0) return "Ponha pelo menos uma caixinha.";
  const rest = subtractMoney(whole, sumMoney(found.map((part) => part.amount)));
  if (rest.startsWith("-")) return "As caixinhas somam mais do que há nela.";
  return { total: whole, parts: found };
}

export type Movement = { kind: "balance" | "deposit" | "withdrawal"; amount: string };

/**
 * O saldo de hoje e o que a pessoa pôs ou tirou desde o último: sem isso, o depósito viraria
 * rendimento. O saldo vai primeiro: se o envio parar no meio, repetir não soma duas vezes.
 */
export function readBalance(draft: {
  balance: string;
  stored: string;
  taken: string;
}): Movement[] | string {
  const balance = parseDecimalInput(draft.balance, 2);
  if (balance === null) return `Diga quanto há nela hoje (${DECIMAL_HINT}).`;
  const found: Movement[] = [{ kind: "balance", amount: balance }];
  for (const [kind, text] of [
    ["deposit", draft.stored],
    ["withdrawal", draft.taken],
  ] as const) {
    if (!text.trim()) continue;
    const amount = parseDecimalInput(text, 2);
    if (amount === null) return `Valor inválido (${DECIMAL_HINT}).`;
    if (toCents(amount) > BigInt(0)) found.push({ kind, amount });
  }
  return found;
}
