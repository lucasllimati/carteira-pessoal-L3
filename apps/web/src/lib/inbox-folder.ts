/**
 * Pasta de notas e extratos no computador da pessoa. Ela escolhe a pasta uma vez; o navegador
 * lê os arquivos novos aqui mesmo e nada vai ao servidor antes de "Importar". Só no Chrome e
 * no Edge do computador (`showDirectoryPicker`); nos outros, a tela não oferece.
 *
 * Fica no IndexedDB, por conta: a permissão da pasta e as marcas do que já foi visto (nome,
 * tamanho e data), nunca o conteúdo.
 */
const DB = "carteira-pasta";
const STORE = "pasta";
const EXTENSIONS = /\.(xlsx|csv|txt|pdf|ofx)$/i;
const MAX_FILES = 300;
const MAX_SEEN = 2000;

type Folder = FileSystemDirectoryHandle & {
  values(): AsyncIterable<FileSystemHandle>;
  queryPermission(options: { mode: "read" }): Promise<PermissionState>;
  requestPermission(options: { mode: "read" }): Promise<PermissionState>;
};
type Saved = { folder: Folder; seen: string[] };
type Picker = { showDirectoryPicker?: (options: { id: string }) => Promise<Folder> };

export type InboxState =
  | { kind: "unsupported" }
  | { kind: "none" }
  | { kind: "locked"; name: string }
  | { kind: "open"; name: string; files: File[] };

export const canWatchFolder = () =>
  typeof window !== "undefined" && "showDirectoryPicker" in window && "indexedDB" in window;

export const markOf = (file: { name: string; size: number; lastModified: number }) =>
  `${file.name}|${file.size}|${file.lastModified}`;

/** Os que interessam e ainda não foram vistos, do mais novo para o mais antigo. */
export function unseen(files: readonly File[], seen: readonly string[]): File[] {
  const known = new Set(seen);
  return files
    .filter((file) => EXTENSIONS.test(file.name) && file.size > 0 && !known.has(markOf(file)))
    .sort((a, b) => b.lastModified - a.lastModified);
}

function store<T>(mode: IDBTransactionMode, work: (s: IDBObjectStore) => IDBRequest<T>) {
  return new Promise<T>((resolve, reject) => {
    const opening = indexedDB.open(DB, 1);
    opening.onupgradeneeded = () => opening.result.createObjectStore(STORE);
    opening.onerror = () => reject(opening.error);
    opening.onsuccess = () => {
      const db = opening.result;
      const request = work(db.transaction(STORE, mode).objectStore(STORE));
      request.onsuccess = () => {
        resolve(request.result);
        db.close();
      };
      request.onerror = () => {
        reject(request.error);
        db.close();
      };
    };
  });
}

const read = (email: string) =>
  store<Saved | undefined>("readonly", (s) => s.get(email) as IDBRequest<Saved | undefined>);
const write = (email: string, saved: Saved) => store("readwrite", (s) => s.put(saved, email));

async function filesIn(folder: Folder): Promise<File[]> {
  const files: File[] = [];
  for await (const entry of folder.values()) {
    if (entry.kind !== "file" || !EXTENSIONS.test(entry.name)) continue;
    files.push(await (entry as FileSystemFileHandle).getFile());
    if (files.length >= MAX_FILES) break;
  }
  return files;
}

async function open({ folder, seen }: Saved): Promise<InboxState> {
  return { kind: "open", name: folder.name, files: unseen(await filesIn(folder), seen) };
}

/** Sem perguntar nada: `locked` quando o navegador quer um clique para liberar de novo. */
export async function readInbox(email: string): Promise<InboxState> {
  if (!canWatchFolder()) return { kind: "unsupported" };
  const saved = await read(email);
  if (!saved) return { kind: "none" };
  const allowed = (await saved.folder.queryPermission({ mode: "read" })) === "granted";
  return allowed ? open(saved) : { kind: "locked", name: saved.folder.name };
}

/** Precisa de um clique da pessoa. */
export async function unlockInbox(email: string): Promise<InboxState> {
  const saved = await read(email);
  if (!saved) return { kind: "none" };
  const allowed = (await saved.folder.requestPermission({ mode: "read" })) === "granted";
  return allowed ? open(saved) : { kind: "locked", name: saved.folder.name };
}

/** Escolhe a pasta. O que já está nela aparece como novo: importar de novo não duplica. */
export async function chooseInbox(email: string): Promise<InboxState> {
  const picker = (window as Picker).showDirectoryPicker;
  if (!picker) return { kind: "unsupported" };
  const saved: Saved = { folder: await picker.call(window, { id: "carteira" }), seen: [] };
  await write(email, saved);
  return open(saved);
}

export async function markSeen(email: string, files: readonly File[]): Promise<void> {
  const saved = await read(email);
  if (!saved) return;
  const seen = [...new Set([...saved.seen, ...files.map(markOf)])].slice(-MAX_SEEN);
  await write(email, { ...saved, seen });
}

export const forgetInbox = (email: string) => store("readwrite", (s) => s.delete(email));
