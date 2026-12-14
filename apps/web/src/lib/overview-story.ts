/**
 * Frase-resumo no topo da Visão geral (plano 2026-12-11, 8.2): conta o mês antes dos
 * gráficos com o que a tela já carrega. A bolsa no mês contra o CDI (a mesma conta de
 * "Quanto a bolsa rendeu"), os proventos que caíram no mês e quantos ativos estão no teto ou abaixo
 * do preço teto. Com "ocultar valores", a frase fica sem números.
 */
import { compareDecimal } from "./analysis";
import type { CurrencyCode } from "./format";
import { formatMoney, formatPercent } from "./format";
import type { GainLine } from "./returns";

const unsigned = (pct: string, hidden: boolean) =>
  formatPercent(pct.replace(/^-/, ""), hidden).replace("+", "");

export function overviewStory(input: {
  month: GainLine | null;
  incomeThisMonth: string | null;
  belowCeiling: number;
  currency: CurrencyCode;
  hidden: boolean;
}): string | null {
  const { month, incomeThisMonth, belowCeiling, currency, hidden } = input;
  const parts: string[] = [];
  const show = (text: string) => (hidden ? "" : ` ${text}`);
  if (month?.pct != null) {
    const move = compareDecimal(month.pct, "0");
    let text =
      move === 0
        ? "sua carteira na bolsa ficou estável este mês"
        : `sua carteira na bolsa ${move > 0 ? "subiu" : "caiu"}${show(unsigned(month.pct, hidden))} este mês`;
    if (month.cdi !== null) {
      const vs = compareDecimal(month.pct, month.cdi);
      const where = vs > 0 ? "acima do" : vs < 0 ? "abaixo do" : "igual ao";
      text += `, ${where} CDI${hidden ? "" : ` (${unsigned(month.cdi, false)})`}`;
    }
    parts.push(text);
  }
  if (incomeThisMonth !== null && compareDecimal(incomeThisMonth, "0") > 0) {
    const money = hidden ? "" : ` ${formatMoney(incomeThisMonth, currency)}`;
    parts.push(
      parts.length === 0
        ? `você recebeu${money}${hidden ? " proventos" : " de proventos"} este mês`
        : `você recebeu${money}${hidden ? " proventos" : " de proventos"}`,
    );
  }
  if (belowCeiling > 0) {
    // Oculto, nem a contagem: o selo do menu também some (mesma regra).
    parts.push(
      hidden
        ? "há ativos no preço teto ou abaixo"
        : `${belowCeiling} ${belowCeiling === 1 ? "ativo está" : "ativos estão"} no preço teto ou abaixo`,
    );
  }
  if (parts.length === 0) return null;
  const sentence = `${parts.join("; ")}.`;
  return sentence.charAt(0).toUpperCase() + sentence.slice(1);
}
