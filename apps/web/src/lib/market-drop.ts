/**
 * "E se a bolsa cair?": quanto dos investimentos sobraria com uma queda da bolsa e uma
 * variação do dólar ao mesmo tempo. É uma simulação em centavos, nunca uma previsão.
 */
import {
  convertMoney,
  fromCents,
  percentOf,
  ratio,
  subtractMoney,
  sumMoney,
  toCents,
} from "./decimal";
import { dollarEffect } from "./dollar-exposure";

export type DropInput = {
  /** Por moeda, na moeda dela: o total investido e quanto dele não é da bolsa. */
  brl: { total: string; outside: string };
  usd: { total: string; outside: string };
  /** PTAX; `null` = sem cotação (só vale sem nada em dólar). */
  rate: string | null;
  /** "30" = queda de 30%. */
  drop: string;
  /** "10" ou "-10": variação do dólar. */
  dollar: string;
};
export type DropResult = {
  before: string;
  after: string;
  lost: string;
  /** Perda em % do total. */
  lostPct: string | null;
  /** Quanto o que sobrou precisa subir para voltar; `null` se nada sobra ou nada se perde. */
  toRecover: string | null;
};

const HUNDRED_PCT = BigInt(10000);

export function marketDrop(input: DropInput): DropResult | null {
  const drop = toCents(input.drop);
  if (drop < BigInt(0) || drop > HUNDRED_PCT) return null;
  const hasUsd = toCents(input.usd.total) > BigInt(0);
  if (hasUsd && input.rate === null) return null;
  const left = ratio(fromCents(HUNDRED_PCT - drop), "100", 4) ?? "0";
  const fallen = (part: { total: string; outside: string }) =>
    sumMoney([part.outside, convertMoney(subtractMoney(part.total, part.outside), left)]);
  const inReais = (value: string) => (hasUsd ? convertMoney(value, input.rate ?? "0") : "0.00");
  const abroad = inReais(fallen(input.usd));
  const effect = dollarEffect(abroad, input.dollar);
  if (effect === null) return null;
  const before = sumMoney([input.brl.total, inReais(input.usd.total)]);
  const after = sumMoney([fallen(input.brl), abroad, effect]);
  const lost = subtractMoney(before, after);
  return {
    before,
    after,
    lost,
    lostPct: percentOf(lost, before),
    toRecover:
      toCents(after) > BigInt(0) && toCents(lost) > BigInt(0) ? percentOf(lost, after) : null,
  };
}
