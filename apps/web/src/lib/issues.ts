import type { PortfolioIssue } from "./api";
import { formatDate, formatMoney, formatPrice, formatQuantity, formatShare } from "./format";

export type IssueText = { title: string; detail: string };

/** Identifica o aviso na lista: um ativo pode ter vários (um por provento ou lançamento). */
export const issueKey = (issue: PortfolioIssue) =>
  [issue.kind, issue.ticker, issue.trade_id, issue.income_id, issue.other]
    .map((part) => part ?? "")
    .join("-");

/** O que está errado e por que importa, em palavras de quem não é técnico. */
export function describeIssue(issue: PortfolioIssue, hidden = false): IssueText {
  switch (issue.kind) {
    case "cost_pending":
      return {
        title: "Custo a informar",
        detail:
          "Bonificação ou subscrição sem o valor por ação: o preço médio está menor do que o real.",
      };
    case "zero_cost":
      return {
        title: "Custo zero",
        detail: "A posição não custou nada: confira o preço das compras deste ativo.",
      };
    case "ticker_change":
      return {
        title: `Parece que ${issue.other} virou ${issue.ticker}`,
        detail: `${issue.ticker} entrou sem custo com a mesma quantidade de ${issue.other}, que parou de mudar. Juntar o histórico leva o preço médio de ${issue.other} para ${issue.ticker}.`,
      };
    case "price_outlier": {
      const currency = issue.currency ?? "BRL";
      const deviation = issue.deviation ?? "0";
      const direction = deviation.startsWith("-") ? "abaixo" : "acima";
      const price = (amount: string | null) =>
        hidden ? "••••" : formatPrice(amount ?? "0", currency);
      // O fechamento é público: com a diferença exata daria para calcular o preço escondido.
      const size = hidden ? "muito" : formatShare(deviation.replace("-", ""));
      return {
        title: "Preço fora da curva",
        detail: `Em ${formatDate(issue.trade_date ?? "")}, ${price(issue.price)} por ação, ${size} ${direction} do fechamento (${price(issue.close)}). Use o preço e a quantidade do dia da negociação, sem o ajuste de desdobramentos que vieram depois.`,
      };
    }
    case "value_outlier": {
      const money = (amount: string | null) =>
        formatMoney(amount ?? "0", issue.currency ?? "BRL", hidden);
      return {
        title: "Valor muito acima do comum",
        detail: `Em ${formatDate(issue.trade_date ?? "")}, ${formatQuantity(issue.quantity ?? "0", hidden)} unidades no total de ${money(issue.price)}. Os seus lançamentos costumam ficar perto de ${money(issue.close)}. Confira se não sobrou zero na quantidade ou no preço.`,
      };
    }
    case "income_without_position":
      return {
        title: "Provento sem cotas na data com",
        detail: `${issue.ticker} pago em ${formatDate(issue.pay_date ?? "")}: em ${formatDate(issue.ex_date ?? "")} a carteira não tinha cotas. O valor ficou como estava; confira o lançamento ou exclua o provento.`,
      };
    case "income_quantity_mismatch":
      return {
        title: "Provento do extrato não bate com a carteira",
        detail: `${issue.ticker} pago em ${formatDate(issue.pay_date ?? "")}: o extrato pagou por ${formatQuantity(issue.quantity ?? "0", hidden)} cotas e a carteira tem ${formatQuantity(issue.held ?? "0", hidden)}. Falta lançar alguma compra ou venda?`,
      };
  }
}

/** Os que mudam o preço médio primeiro, depois os de valor e de preço; dentro de cada, pelo código. */
export function sortIssues(items: readonly PortfolioIssue[]): PortfolioIssue[] {
  const rank = {
    ticker_change: 0,
    cost_pending: 1,
    zero_cost: 2,
    value_outlier: 3,
    price_outlier: 4,
    income_without_position: 5,
    income_quantity_mismatch: 6,
  } as const;
  return [...items].sort(
    (a, b) =>
      rank[a.kind] - rank[b.kind] ||
      a.ticker.localeCompare(b.ticker) ||
      (a.trade_date ?? "").localeCompare(b.trade_date ?? ""),
  );
}
