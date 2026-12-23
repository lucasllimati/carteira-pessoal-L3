import type { RightsMove, RightsPosition } from "./api";
import { pick } from "./plural";

const MOVE: Record<RightsMove["kind"], string> = {
  received: "Direito recebido",
  bought: "Compra de direitos",
  sold: "Venda ou cessão",
  exercised: "Exercido (subscrição)",
  lapsed: "Não exercido",
  receipt: "Recibo de subscrição",
  converted: "Convertido no papel",
};

export function rightsMoveText(move: RightsMove): string {
  return MOVE[move.kind];
}

/** "Direito de XPML11", "Recibo de XPML11" (ou só o tipo, sem o papel). */
export function rightsKindText(position: RightsPosition): string {
  const kind = position.kind === "right" ? "Direito" : "Recibo";
  return position.main_ticker ? `${kind} de ${position.main_ticker}` : kind;
}

export function isOpen(position: RightsPosition): boolean {
  return Number(position.quantity) > 0;
}

/** O que aconteceu com o que não está mais na carteira, em uma frase curta. */
export function rightsOutcome(position: RightsPosition, hidden = false): string {
  if (isOpen(position)) return position.kind === "right" ? "Em aberto" : "Aguardando conversão";
  const parts: string[] = [];
  // Com os valores ocultos o plural é sempre o do muitos: o singular revelaria que é 1.
  const add = (value: string, singular: string, plural: string) => {
    if (Number(value) <= 0) return;
    const word = hidden ? plural : pick(Number(value), singular, plural);
    parts.push(`${hidden ? "••" : value.replace(".", ",")} ${word}`);
  };
  add(position.exercised, "exercido", "exercidos");
  add(position.converted, "convertido", "convertidos");
  add(position.lapsed, "não exercido", "não exercidos");
  if (position.sold !== null || position.sold_without_price) parts.push("com venda registrada");
  return parts.length ? parts.join(", ") : "Encerrado";
}

/** Abertos primeiro, depois pelo código. */
export function sortRights(positions: RightsPosition[]): RightsPosition[] {
  return [...positions].sort(
    (a, b) => Number(isOpen(b)) - Number(isOpen(a)) || a.ticker.localeCompare(b.ticker),
  );
}
