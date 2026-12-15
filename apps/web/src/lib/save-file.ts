import type { ExportedFile } from "./api";

// Safari/iOS e PWA abortam o download se o endereço do arquivo some logo após o clique.
const REVOKE_DOWNLOAD_AFTER_MS = 30_000;

/** Entrega ao navegador um arquivo que veio da API. */
export function saveFile({ blob, fileName }: ExportedFile): void {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = fileName;
  link.hidden = true;
  document.body.append(link); // navegadores antigos ignoram clique em link fora da página
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), REVOKE_DOWNLOAD_AFTER_MS);
}
