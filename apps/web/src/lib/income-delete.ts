/** Textos da exclusão de um provento (a pergunta e o que acontece depois). */
import type { IncomeEventItem } from "./api";
import { formatDate } from "./format";

export function incomeDeleteQuestion(event: IncomeEventItem): string {
  return `Excluir o provento de ${event.ticker} pago em ${formatDate(event.pay_date)}?`;
}

/**
 * O que a exclusão faz. O total sai da carteira, do rendimento e do imposto. O do arquivo fica
 * lembrado (importar de novo não o traz); o estimado, dispensado (a busca não o traz de volta).
 */
export function incomeDeleteNote(event: IncomeEventItem): string {
  const effect = "O valor sai dos proventos, do rendimento e do imposto.";
  if (event.source === "import") {
    const file = event.import_file_name ?? "o arquivo";
    return `${effect} Importar ${file} de novo, ou outro arquivo com esta linha, não traz de volta; a Lixeira traz, por 30 dias.`;
  }
  if (event.source === "auto") return `${effect} A busca e a conferência não trazem de volta.`;
  return `${effect} Fica 30 dias na Lixeira.`;
}
