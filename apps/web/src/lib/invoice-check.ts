/** O que dizer da diferença entre a fatura do banco e a do app. */
import type { InvoiceCheck, InvoiceHint } from "./api";
import { formatMoney, type CurrencyCode } from "./format";

export const HINT_TEXT: Record<InvoiceHint["kind"], string> = {
  installment: "Parcela prevista que ainda não chegou no app",
  neighbor: "Está na fatura vizinha: pode ser desta",
  repeated: "Aparece mais de uma vez: pode estar em dobro",
  extra: "Tem o valor da diferença: pode ser de outra fatura",
};

export function checkText(check: InvoiceCheck, currency: CurrencyCode, hidden: boolean) {
  if (/^-?0(\.0+)?$/.test(check.difference)) {
    return { ok: true, text: "Bate com o banco." };
  }
  const less = check.difference.startsWith("-");
  const value = formatMoney(check.difference.replace("-", ""), currency, hidden);
  return {
    ok: false,
    text: less
      ? `O app soma ${value} a mais que o banco.`
      : `Faltam ${value} no app para chegar no total do banco.`,
  };
}
