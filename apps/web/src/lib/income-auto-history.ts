/**
 * "Buscar sozinho" do histórico do Yahoo (ADR 0025): uma vez por dia, do começo do mês passado
 * até hoje. Quem ficou mais tempo sem abrir o app volta até o mês anterior ao da última busca.
 * Só neste navegador, por pessoa e carteira, e só se a pessoa ligou.
 */
import { getActivePortfolio } from "./active-portfolio";
import { applyYahooHistory, type IncomeHistoryResult } from "./api";
import { ownerTag } from "./start-screen";

const ON = "carteira:income-auto";
const LAST = "carteira:income-auto-last";
const WHOLE = 240;

const onKey = (email: string) => `${ON}:${ownerTag(email)}`;
const lastKey = (email: string) => `${LAST}:${ownerTag(email)}:${getActivePortfolio() ?? ""}`;

function read(key: string): string | null {
  try {
    return globalThis.localStorage?.getItem(key) ?? null;
  } catch {
    return null;
  }
}

function write(key: string, value: string): void {
  try {
    globalThis.localStorage?.setItem(key, value);
  } catch {
    // armazenamento bloqueado: a escolha só não é lembrada
  }
}

export const isAutoOn = (email: string): boolean => read(onKey(email)) === "1";
export const setAuto = (email: string, on: boolean): void => write(onKey(email), on ? "1" : "0");
export const lastAuto = (email: string): string | null => read(lastKey(email));

/** Do mês anterior ao da última busca até o atual: no mínimo, o passado e este. */
export function monthsToCatchUp(last: string | null, today: string): number {
  if (last === null || last > today) return 2;
  const index = (iso: string) => Number(iso.slice(0, 4)) * 12 + Number(iso.slice(5, 7));
  return Math.min(index(today) - index(last) + 2, WHOLE);
}

/** Lança o que falta como estimado; a busca só conta como feita se respondeu. */
export async function catchUp(email: string, today: string): Promise<IncomeHistoryResult> {
  const key = lastKey(email);
  const months = monthsToCatchUp(read(key), today);
  const result = await applyYahooHistory({ months, add_missing: true, fix: [] });
  write(key, today);
  return result;
}

let running: string | null = null;

/** `null` quando está desligada, já rodou hoje ou está rodando nesta aba. */
export function dailyHistory(email: string, today: string): Promise<IncomeHistoryResult> | null {
  const key = `${today}|${lastKey(email)}`;
  if (!isAutoOn(email) || lastAuto(email) === today || running === key) return null;
  running = key;
  return catchUp(email, today).finally(() => {
    if (running === key) running = null;
  });
}
