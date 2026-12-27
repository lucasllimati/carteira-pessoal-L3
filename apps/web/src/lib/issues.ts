import type { PortfolioIssue, TradeSide } from "./api";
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
    case "sale_shortfall":
      return {
        title: "Venda maior que a posição",
        detail: `Em ${formatDate(issue.trade_date ?? "")} a venda foi de ${formatQuantity(issue.quantity ?? "0", hidden)} e a carteira tinha ${formatQuantity(issue.held ?? "0", hidden)}. Falta uma compra, bonificação ou desdobramento antes dessa data, ou a quantidade da venda está a mais. Até corrigir, o resultado dessa venda fica incompleto.`,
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
    case "round_trip":
      return {
        title: "Saiu e voltou: foi empréstimo?",
        detail: `O arquivo traz uma venda em ${formatDate(issue.trade_date ?? "")} e uma compra em ${formatDate(issue.back_on ?? "")}, as duas de ${formatQuantity(issue.quantity ?? "0", hidden)} a ${hidden ? "••••" : formatPrice(issue.price ?? "0", issue.currency ?? "BRL")}. Com a mesma quantidade e o mesmo preço, costuma ser ação emprestada, que continua sua. Se for, tiramos as duas, e o preço médio e o imposto deixam de contar essa venda.`,
      };
    case "loan_return":
      return {
        title: "Esta compra é a volta de um empréstimo?",
        detail: `Em ${formatDate(issue.out_on ?? "")} o extrato mostrou ${formatQuantity(issue.quantity ?? "0", hidden)} saindo sem preço, como acontece quando ações são emprestadas. A compra de ${formatDate(issue.trade_date ?? "")} tem a mesma quantidade. Se for a volta delas, tiramos a compra: elas nunca deixaram de ser suas.`,
      };
    case "income_without_position":
      return {
        title: "Provento sem cotas na data com",
        detail: `${issue.ticker} pago em ${formatDate(issue.pay_date ?? "")}: em ${formatDate(issue.ex_date ?? "")} a carteira não tinha cotas. O valor ficou como estava; confira o lançamento ou exclua o provento.`,
      };
    case "income_quantity_mismatch":
      return {
        title: "Provento do extrato não bate com a carteira",
        detail: `${issue.ticker} pago em ${formatDate(issue.pay_date ?? "")}: o extrato pagou por ${formatQuantity(issue.quantity ?? "0", hidden)} cotas e a carteira tem ${formatQuantity(issue.held ?? "0", hidden)}. Falta lançar alguma compra ou venda?${issue.ex_date ? "" : ` ${WITHOUT_EX_DATE}`}`,
      };
  }
}

const RANK: Record<PortfolioIssue["kind"], number> = {
  ticker_change: 0,
  sale_shortfall: 1,
  round_trip: 2,
  loan_return: 3,
  cost_pending: 4,
  zero_cost: 5,
  value_outlier: 6,
  price_outlier: 7,
  income_without_position: 8,
  income_quantity_mismatch: 9,
};

/** Avisos que fazem o patrimônio ou o resultado parecer errado: os únicos na Visão geral. */
export function changesTotals(issue: PortfolioIssue): boolean {
  return ["sale_shortfall", "round_trip", "loan_return", "value_outlier", "price_outlier"].includes(
    issue.kind,
  );
}

/** Os que mudam o preço médio primeiro, depois os de valor e de preço; dentro de cada, pelo código. */
export function sortIssues(items: readonly PortfolioIssue[]): PortfolioIssue[] {
  return [...items].sort(
    (a, b) =>
      RANK[a.kind] - RANK[b.kind] ||
      a.ticker.localeCompare(b.ticker) ||
      (a.trade_date ?? "").localeCompare(b.trade_date ?? ""),
  );
}

/** Nome curto de cada tipo com a contagem, para o resumo do ativo ("12 proventos não batem"). */
export function kindSummary(kind: PortfolioIssue["kind"], count: number): string {
  const one = count === 1;
  switch (kind) {
    case "ticker_change":
      return "troca de código";
    case "sale_shortfall":
      return one ? "venda maior que a posição" : `${count} vendas maiores que a posição`;
    case "cost_pending":
      return one ? "custo a informar" : `${count} custos a informar`;
    case "zero_cost":
      return "custo zero";
    case "round_trip":
    case "loan_return":
      return one ? "possível empréstimo" : `${count} possíveis empréstimos`;
    case "value_outlier":
      return one ? "valor fora do padrão" : `${count} valores fora do padrão`;
    case "price_outlier":
      return one ? "preço fora da curva" : `${count} preços fora da curva`;
    case "income_without_position":
      return one ? "provento sem cotas" : `${count} proventos sem cotas`;
    case "income_quantity_mismatch":
      return one ? "provento não bate" : `${count} proventos não batem`;
  }
}

export type AssetIssues = {
  ticker: string;
  items: PortfolioIssue[];
  /** Tipos presentes, do mais grave ao menos grave, com quantos de cada. */
  kinds: { kind: PortfolioIssue["kind"]; count: number }[];
};

/**
 * Os avisos agrupados por ativo: um ativo com 20 proventos que não batem vira uma linha.
 * Ordem: o ativo com o aviso mais grave primeiro; empate, o que tem mais avisos; depois o código.
 */
export function groupByAsset(items: readonly PortfolioIssue[]): AssetIssues[] {
  const byTicker = new Map<string, PortfolioIssue[]>();
  for (const issue of sortIssues(items)) {
    byTicker.set(issue.ticker, [...(byTicker.get(issue.ticker) ?? []), issue]);
  }
  const groups = [...byTicker.entries()].map(([ticker, list]) => {
    const counts = new Map<PortfolioIssue["kind"], number>();
    for (const issue of list) counts.set(issue.kind, (counts.get(issue.kind) ?? 0) + 1);
    const kinds = [...counts.entries()]
      .sort(([a], [b]) => RANK[a] - RANK[b])
      .map(([kind, count]) => ({ kind, count }));
    return { ticker, items: list, kinds };
  });
  return groups.sort(
    (a, b) =>
      RANK[a.kinds[0].kind] - RANK[b.kinds[0].kind] ||
      b.items.length - a.items.length ||
      a.ticker.localeCompare(b.ticker),
  );
}

// Quantidades chegam com até 10 casas: a diferença é feita em inteiros, sem `number`.
const SCALE = 10;
function toUnits(value: string): bigint {
  const [whole, fraction = ""] = value.replace("-", "").split(".");
  const units =
    BigInt(whole || "0") * BigInt(10) ** BigInt(SCALE) +
    BigInt(fraction.padEnd(SCALE, "0").slice(0, SCALE));
  return value.startsWith("-") ? -units : units;
}
function fromUnits(units: bigint): string {
  const negative = units < BigInt(0);
  const absolute = negative ? -units : units;
  const base = BigInt(10) ** BigInt(SCALE);
  const fraction = (absolute % base).toString().padStart(SCALE, "0").replace(/0+$/, "");
  return `${negative ? "-" : ""}${absolute / base}${fraction ? `.${fraction}` : ""}`;
}

/** Quanto falta para a venda maior que a posição fechar (vendido menos o que havia). */
export function saleShortage(issue: PortfolioIssue): string {
  return fromUnits(toUnits(issue.quantity ?? "0") - toUnits(issue.held ?? "0"));
}

/** O lançamento que falta para a diferença (carteira menos extrato) fechar: a carteira com
 * menos que o extrato pede uma compra; com mais, uma venda. */
export function missingTrade(difference: string): { side: TradeSide; quantity: string } {
  return {
    side: difference.startsWith("-") ? "buy" : "sell",
    quantity: difference.replace("-", ""),
  };
}

export type MismatchRun = {
  first: string;
  last: string;
  count: number;
  /** Carteira menos extrato: positivo = a carteira tem a mais. */
  difference: string;
  issues: PortfolioIssue[];
};

/**
 * Proventos que não batem, em trechos seguidos com a mesma diferença (carteira − extrato):
 * "de jun/2022 a mar/2023 a carteira tinha 10 a mais" aponta para um lançamento só,
 * em vez de 10 avisos iguais. Em ordem de pagamento.
 */
export function mismatchRuns(items: readonly PortfolioIssue[]): MismatchRun[] {
  const list = items
    .filter((issue) => issue.kind === "income_quantity_mismatch" && issue.quantity && issue.held)
    .sort((a, b) => (a.pay_date ?? "").localeCompare(b.pay_date ?? ""));
  const runs: MismatchRun[] = [];
  for (const issue of list) {
    const difference = fromUnits(toUnits(issue.held!) - toUnits(issue.quantity!));
    const day = issue.pay_date ?? "";
    const current = runs.at(-1);
    if (current && current.difference === difference) {
      current.last = day;
      current.count += 1;
      current.issues.push(issue);
    } else {
      runs.push({ first: day, last: day, count: 1, difference, issues: [issue] });
    }
  }
  return runs;
}

/**
 * O extrato da B3 só traz o pagamento: sem a data com, a conferência olha a quantidade
 * perto dele e acusa diferença quando houve compra ou venda entre a data com e o pagamento.
 */
export const WITHOUT_EX_DATE =
  "Sem a data com: busque os proventos na B3 (em Proventos) ou abra o provento e informe a data com.";

/** O que a diferença sugere, em palavras simples. */
export function mismatchHint(difference: string, hidden = false, rights = false): string {
  const amount = formatQuantity(difference.replace("-", ""), hidden);
  if (rights) {
    // Direitos e recibos vêm do extrato da B3, não dos lançamentos (ADR 0030).
    return difference.startsWith("-")
      ? `Os movimentos de subscrição guardados mostram ${amount} a menos do que o extrato pagou. Direitos e recibos entram pelo extrato de Movimentação da B3, não por lançamento: envie de novo o arquivo do período da subscrição em Importar (entram só os movimentos que faltam). Se o extrato não traz esses movimentos, use "Está certo".`
      : `Os movimentos de subscrição guardados mostram ${amount} a mais do que o extrato pagou: confira em Posições, em "Direitos e recibos de subscrição".`;
  }
  return difference.startsWith("-")
    ? `A carteira tinha ${amount} a menos do que o extrato pagou: falta lançar uma compra, bonificação ou subscrição antes dessas datas, ou uma venda está a mais.`
    : `A carteira tinha ${amount} a mais do que o extrato pagou: falta lançar uma venda ou um grupamento antes dessas datas, ou uma compra está a mais ou duplicada.`;
}

// Final do direito ou recibo de subscrição; espelha `_RIGHTS_TARGET` em `domain/asset_group.py`.
const RIGHTS_SUFFIXES = new Set(["1", "2", "9", "10", "12", "13", "14", "15"]);

/** Direito ou recibo de subscrição (KNRI12, KNRI13, ABCB9...): a quantidade vem do extrato. */
export function isRightsCode(code: string): boolean {
  const match = /^[A-Z]{3}[A-Z0-9](\d{1,2})$/.exec(code);
  return match !== null && RIGHTS_SUFFIXES.has(match[1] ?? "");
}

/** Comentário curto na linha do histórico apontada pelo aviso. */
export function rowComment(issue: PortfolioIssue, hidden = false): string {
  switch (issue.kind) {
    case "income_quantity_mismatch":
      return issue.ex_date
        ? `O extrato pagou por ${formatQuantity(issue.quantity ?? "0", hidden)}; a carteira tinha ${formatQuantity(issue.held ?? "0", hidden)} na data com.`
        : `O extrato pagou por ${formatQuantity(issue.quantity ?? "0", hidden)}; a carteira tinha ${formatQuantity(issue.held ?? "0", hidden)} perto do pagamento. ${WITHOUT_EX_DATE}`;
    case "income_without_position":
      return "A carteira não tinha cotas na data com deste provento.";
    case "sale_shortfall":
      return `A carteira tinha ${formatQuantity(issue.held ?? "0", hidden)} para vender: falta uma compra antes ou a quantidade está a mais.`;
    case "price_outlier":
    case "value_outlier":
      return describeIssue(issue, hidden).title + ": confira quantidade e preço.";
    case "round_trip":
    case "loan_return":
      return describeIssue(issue, hidden).title;
    default:
      return describeIssue(issue, hidden).title + ".";
  }
}

/** Ids das linhas do histórico apontadas pelos avisos, com o comentário de cada uma. */
export function flaggedRows(items: readonly PortfolioIssue[], hidden = false): Map<string, string> {
  const rows = new Map<string, string>();
  for (const issue of items) {
    const id = issue.trade_id ?? issue.income_id;
    if (id) rows.set(id, rowComment(issue, hidden));
    if (issue.other_id) rows.set(issue.other_id, rowComment(issue, hidden));
  }
  return rows;
}
