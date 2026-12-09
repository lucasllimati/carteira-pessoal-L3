/** Comprovantes de Finanças: o que a tela confere antes de enviar e como mostra o tamanho. */
export const MAX_RECEIPT_BYTES = 2 * 1024 * 1024;
export const RECEIPT_ACCEPT = "application/pdf,image/jpeg,image/png,image/webp";

/** Mensagem de erro, ou null se dá para enviar (a API confere o tipo pelos bytes). */
export function receiptError(file: { size: number }): string | null {
  if (file.size === 0) return "O arquivo está vazio.";
  if (file.size > MAX_RECEIPT_BYTES) return "O comprovante passa de 2 MB. Envie uma foto menor.";
  return null;
}

const KB = 1024;

/** 1536 → "1,5 KB"; 2097152 → "2,0 MB". */
export function formatBytes(size: number): string {
  if (size < KB) return `${size} B`;
  const [value, unit] = size < KB * KB ? [size / KB, "KB"] : [size / (KB * KB), "MB"];
  return `${value.toLocaleString("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 })} ${unit}`;
}
