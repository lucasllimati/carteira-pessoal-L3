/**
 * Venda com o custo incompleto (caso fiscal custos-002): faltou lançar uma compra ou o custo
 * de uma bonificação. A API diz quais são (`cost_gaps`) e em que meses o imposto pode mudar
 * (`uncertain`); aqui ficam os textos, iguais em toda tela que mostra o DARF ou os valores
 * da declaração.
 */
import type { CostGap, TaxMonth } from "./api";
import { formatDate } from "./format";

/** Etiqueta curta ao lado do valor que pode mudar. */
export const TO_CHECK = "a conferir";

const MISSING: Record<CostGap["kind"], string> = {
  shortfall: "Vendeu mais do que havia lançado: falta uma compra antes.",
  cost: "Há bonificação, subscrição ou direito sem o custo informado.",
};

export type GapLine = { ticker: string; kind: CostGap["kind"]; text: string };

/** Uma linha por ativo e motivo, na ordem da API (a venda mais antiga primeiro). */
export function gapLines(gaps: readonly CostGap[]): GapLine[] {
  const groups = new Map<string, CostGap[]>();
  for (const gap of gaps) {
    const key = `${gap.ticker} ${gap.kind}`;
    groups.set(key, [...(groups.get(key) ?? []), gap]);
  }
  return [...groups.values()].map((sales) => {
    const [{ ticker, kind, trade_date }] = sales;
    const when =
      sales.length === 1
        ? `venda de ${formatDate(trade_date)}`
        : `${sales.length} vendas, a primeira em ${formatDate(trade_date)}`;
    return { ticker, kind, text: `${when}. ${MISSING[kind]}` };
  });
}

const yearOf = (gap: CostGap) => Number(gap.trade_date.slice(0, 4));

/** Falta uma compra que pode ser do ano ou de antes: a posição de 31/12 dele pode estar menor.
 * A venda de um ano anterior já zerou o ativo e não muda essa data. */
export const shortAt = (gaps: readonly CostGap[], year: number) =>
  gaps.some((gap) => gap.kind === "shortfall" && yearOf(gap) >= year);

/** Alguma venda até o ano está sem todo o custo (a perda que segue também muda). */
export const gapUpTo = (gaps: readonly CostGap[], year: number) =>
  gaps.some((gap) => yearOf(gap) <= year);

/** Por que o imposto do mês ainda pode mudar; `null` = nada a conferir. */
export function doubtText(month: Pick<TaxMonth, "cost_pending" | "uncertain">): string | null {
  if (month.cost_pending) {
    return "Falta o custo de uma venda deste mês, e a parte que falta conta como zero: o imposto certo é outro, em geral menor.";
  }
  if (month.uncertain) {
    return "Falta o custo de uma venda de outro mês: quando ele entrar, o preço médio ou o prejuízo usado aqui pode mudar, e o imposto também.";
  }
  return null;
}
