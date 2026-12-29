/** A busca do topo pede a Finanças que abra um lançamento, sem pôr o texto no endereço. */
export type EntriesRequest = { month: string; search: string };

let waiting: EntriesRequest | null = null;
let listener: ((request: EntriesRequest) => void) | null = null;

export function askEntries(request: EntriesRequest): void {
  if (listener) listener(request);
  else waiting = request;
}

/** Atende o pedido que ficou esperando e os próximos; devolve como parar. */
export function onEntriesAsked(handler: (request: EntriesRequest) => void): () => void {
  listener = handler;
  if (waiting) {
    const request = waiting;
    waiting = null;
    handler(request);
  }
  return () => {
    if (listener === handler) listener = null;
  };
}
