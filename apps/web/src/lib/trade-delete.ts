/** Textos da exclusão de uma compra ou venda (a pergunta e o que acontece depois). */
import type { TradeItem } from "./api";
import { formatDate } from "./format";

export function deleteQuestion(trade: TradeItem): string {
  const kind = trade.side === "buy" ? "compra" : "venda";
  return `Excluir a ${kind} de ${trade.ticker} em ${formatDate(trade.trade_date)}?`;
}

/**
 * O que a exclusão faz. Tudo sai do histórico, então a posição, o preço médio, o resultado e
 * o imposto são refeitos; se veio de arquivo, importar de novo não a traz de volta.
 */
export function deleteNote(trade: TradeItem): string {
  const effect =
    trade.side === "buy"
      ? "Ela sai da carteira e do preço médio, e o resultado das vendas seguintes é refeito."
      : "As cotas voltam para a posição e o resultado dessa venda deixa de contar no imposto.";
  if (trade.source === "import") {
    const file = trade.import_file_name ?? "o arquivo";
    return `${effect} Importar ${file} de novo, ou outro arquivo com esta linha, não traz de volta; a Lixeira traz, por 30 dias.`;
  }
  return `${effect} Fica 30 dias na Lixeira.`;
}

/** Resultado de "Sim, excluir": deu certo, ou o que dizer (e se a exclusão chegou a valer). */
export type DeleteOutcome = { ok: true } | { ok: false; deleted: boolean; message: string };

const REFRESH_FAILED =
  "A exclusão foi feita, mas não deu para atualizar a tela. Recarregue a página para ver.";

/**
 * Exclui e depois atualiza a tela, em dois passos separados: se só a atualização falhar, a
 * pessoa é avisada de que a exclusão valeu (clicar de novo daria "não encontrado").
 */
export async function deleteAndRefresh(
  remove: () => Promise<void>,
  refresh: () => Promise<void> | void,
): Promise<DeleteOutcome> {
  try {
    await remove();
  } catch (error) {
    const message = error instanceof Error ? error.message : "Não foi possível excluir.";
    return { ok: false, deleted: false, message };
  }
  try {
    await refresh();
  } catch {
    return { ok: false, deleted: true, message: REFRESH_FAILED };
  }
  return { ok: true };
}
