/** Textos e contas da busca de eventos que faltam (ADR 0031). */
import type { CorporateEventInput, EventSearch, MissingEvent } from "./api";
import { formatQuantity } from "./format";
import { parseDecimalInput } from "./forms";
import { count, pick } from "./plural";

/** O que a pessoa pode mudar numa linha antes de lançar. */
export type EventDraft = {
  chosen: boolean;
  kind: MissingEvent["kind"];
  quantity: string;
  cost: string;
};

export const eventKey = (item: MissingEvent) => `${item.ticker}|${item.ex_date}|${item.kind}`;

export const newDraft = (item: MissingEvent): EventDraft => ({
  chosen: true,
  kind: item.kind,
  quantity: item.quantity.replace(".", ","),
  cost: "",
});

/** A conta em uma frase: quanto tinha e o que acontece com a fração. */
export function eventReason(item: MissingEvent, hidden: boolean): string {
  const held = `Você tinha ${formatQuantity(item.held, hidden)} antes dele.`;
  if (Number(item.exact) === Number(item.quantity)) return held;
  return `${held} A conta dá ${formatQuantity(item.exact, hidden)}: a B3 vende a fração em leilão e paga em dinheiro.`;
}

/** O pedido de uma linha, ou a mensagem do que falta corrigir. */
export function draftInput(
  item: MissingEvent,
  draft: EventDraft,
): { input: CorporateEventInput } | { error: string } {
  const quantity = parseDecimalInput(draft.quantity, 10);
  if (quantity === null || Number(quantity) <= 0) {
    return { error: `${item.ticker}: quantidade inválida.` };
  }
  const withCost = draft.kind === "bonus" && draft.cost.trim() !== "";
  const cost = withCost ? parseDecimalInput(draft.cost, 8) : null;
  if (withCost && cost === null) return { error: `${item.ticker}: valor por ação inválido.` };
  return {
    input: {
      event_date: item.ex_date,
      ticker: item.ticker,
      kind: draft.kind,
      quantity,
      currency: item.currency,
      unit_cost: cost,
    },
  };
}

/** O que a busca não conseguiu conferir, para a pessoa não achar que está tudo certo. */
export function searchGaps(result: EventSearch): string[] {
  const gaps: string[] = [];
  if (!result.official)
    gaps.push("A B3 não respondeu tudo agora. Tente de novo em alguns minutos.");
  if (result.failed.length > 0) {
    gaps.push(
      `Sem o histórico de ${result.failed.join(", ")} agora: ${pick(result.failed.length, "pode faltar evento dele", "podem faltar eventos deles")}.`,
    );
  }
  if (result.skipped.length > 0) {
    gaps.push(`${count(result.skipped.length, "ativo")} além do limite de 100 por busca.`);
  }
  return gaps;
}
