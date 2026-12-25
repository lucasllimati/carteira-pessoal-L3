/** Textos da exclusão de um evento (desdobro, bonificação, amortização etc.). */
import type { CorporateEventItem, CorporateEventKind } from "./api";
import { formatDate } from "./format";

/** Nome com artigo, para a pergunta ("o desdobro", "a bonificação"). */
const WITH_ARTICLE: Record<CorporateEventKind, string> = {
  split: "o desdobro",
  reverse_split: "o grupamento",
  bonus: "a bonificação",
  subscription: "a subscrição",
  amortization: "a amortização",
};

export function eventDeleteQuestion(event: CorporateEventItem): string {
  return `Excluir ${WITH_ARTICLE[event.kind]} de ${event.ticker} em ${formatDate(event.event_date)}?`;
}

/**
 * O que a exclusão faz. A quantidade e o preço médio do ativo são refeitos. Se o evento veio
 * de arquivo, importar de novo não o traz de volta; só "Trazer de volta" em Importar, com o
 * arquivo, o devolve, e então o custo por ação (que o extrato não traz) volta a ficar pendente.
 */
export function eventDeleteNote(event: CorporateEventItem): string {
  const effect = "A quantidade e o preço médio do ativo são refeitos.";
  if (event.manual) return `${effect} Não dá para desfazer.`;
  const file = event.import_file_name ?? "o arquivo";
  const lostCost = event.unit_cost !== null ? " O custo por ação que você informou se perde." : "";
  return (
    `${effect}${lostCost} Importar ${file} de novo, ou outro arquivo com este evento, não o traz ` +
    'de volta. Para trazer, envie o arquivo em Importar e use "Trazer de volta".'
  );
}
