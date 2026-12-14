/**
 * Frase-resumo de Proventos (plano 2026-12-11, 8.2, nas outras telas): o mês contra a
 * média dos 12 meses fechados e o que ainda vem com data marcada, com o resumo que a tela já tem.
 * Com "ocultar valores", a frase fica sem números.
 */
import { compareDecimal } from "./analysis";
import type { CurrencyCode } from "./format";
import { formatMoney } from "./format";

export function incomeStory(
  summary: {
    currency: CurrencyCode;
    this_month: string;
    monthly_average: string;
    upcoming: string;
  },
  hidden: boolean,
): string | null {
  const money = (value: string) => formatMoney(value, summary.currency);
  const received = compareDecimal(summary.this_month, "0") > 0;
  const hasAverage = compareDecimal(summary.monthly_average, "0") > 0;
  const coming = compareDecimal(summary.upcoming, "0") > 0;
  if (!received && !hasAverage && !coming) return null;
  let text: string;
  if (received) {
    text = `Este mês você recebeu ${hidden ? "proventos" : `${money(summary.this_month)} de proventos`}`;
    if (hasAverage) {
      const vs = compareDecimal(summary.this_month, summary.monthly_average);
      const where = vs > 0 ? "acima da" : vs < 0 ? "abaixo da" : "igual à";
      text += `, ${where} média dos 12 meses fechados${hidden ? "" : ` (${money(summary.monthly_average)})`}`;
    }
  } else {
    text = "Nenhum provento caiu este mês ainda";
  }
  if (coming) {
    text += hidden
      ? "; ainda vem mais com data marcada"
      : `; ainda vêm ${money(summary.upcoming)} com data marcada`;
  }
  return `${text}.`;
}
