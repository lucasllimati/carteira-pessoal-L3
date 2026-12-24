/**
 * Frase-resumo de Proventos (plano 2026-12-11, 8.2, nas outras telas): o mês contra a
 * média dos 12 meses fechados e o que ainda vem com data marcada, com o resumo que a tela já tem.
 * Com "ocultar valores", a frase fica sem números. E as notas dos números: sobre quantos meses
 * é a média e quanto do recebido ainda é estimativa.
 */
import { compareDecimal } from "./analysis";
import type { CurrencyCode } from "./format";
import { formatMoney } from "./format";
import { count } from "./plural";

const YEAR = 12;

/** Sobre quantos meses é a média: os fechados desde o primeiro provento, no máximo 12. */
export function averageNote(months: number): string {
  if (months === 0) return "Começa no próximo mês: ainda não há mês fechado com proventos";
  return months < YEAR
    ? `${months} de 12 meses: conta desde o primeiro provento, sem o mês em curso`
    : "12 meses fechados ÷ 12, sem o mês em curso";
}

/** Quanto do recebido ainda é estimativa do anúncio; `null` quando nada é. */
export function estimatedNote(amount: string, money: (value: string) => string): string | null {
  return compareDecimal(amount, "0") > 0 ? `dos quais ${money(amount)} estimados` : null;
}

export function incomeStory(
  summary: {
    currency: CurrencyCode;
    this_month: string;
    monthly_average: string;
    average_months: number;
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
      const window =
        summary.average_months < YEAR
          ? `de ${count(summary.average_months, "mês fechado", "meses fechados")}`
          : "dos 12 meses fechados";
      text += `, ${where} média ${window}${hidden ? "" : ` (${money(summary.monthly_average)})`}`;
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
