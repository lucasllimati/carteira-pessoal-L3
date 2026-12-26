/** O arquivo que chegou pelo "Compartilhar" de outro app (Android, com o app instalado). */

const ANSWER_MS = 3_000;

/** Deixa o app instalado pronto para receber. No navegador comum não há o que ligar. */
export async function prepareSharing(): Promise<void> {
  if (!("serviceWorker" in navigator)) return;
  if (!window.matchMedia("(display-mode: standalone)").matches) return;
  try {
    await navigator.serviceWorker.register("/sw.js", { scope: "/", updateViaCache: "none" });
  } catch {
    // Sem ele, a tela de importar funciona como sempre.
  }
}

/** Pede o arquivo ao service worker, que o entrega uma vez só; `null` se não há nenhum. */
export async function takeSharedFile(): Promise<File | null> {
  if (!("serviceWorker" in navigator)) return null;
  const worker = (await navigator.serviceWorker.getRegistration("/"))?.active;
  if (!worker) return null;
  return new Promise((resolve) => {
    const { port1, port2 } = new MessageChannel();
    const timer = setTimeout(() => resolve(null), ANSWER_MS);
    port1.onmessage = (event: MessageEvent<File | null>) => {
      clearTimeout(timer);
      port1.close();
      resolve(event.data);
    };
    worker.postMessage("shared-file", [port2]);
  });
}

export type Destination = "investimentos" | "financas";

/** Para onde o arquivo pode ir, pelo nome: OFX é sempre de banco; planilha pode ser dos dois. */
export function destinations(fileName: string): Destination[] {
  const kind = /\.([a-z0-9]+)$/i.exec(fileName)?.[1].toLowerCase();
  if (kind === "ofx") return ["financas"];
  if (kind === "xlsx" || kind === "csv") return ["investimentos", "financas"];
  return kind === "txt" ? ["investimentos"] : [];
}

let held: { to: Destination; file: File } | null = null;

/** Guarda o arquivo só na memória da página, até a tela escolhida abrir. */
export function holdFile(to: Destination, file: File): void {
  held = { to, file };
}
/** O arquivo guardado para esta tela; não o tira daqui (o React pode montar duas vezes). */
export const heldFile = (to: Destination): File | null => (held?.to === to ? held.file : null);
export function dropHeldFile(): void {
  held = null;
}
