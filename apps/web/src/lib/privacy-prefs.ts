/**
 * Privacidade neste navegador: abrir sempre com os valores ocultos e sair sozinho depois de
 * um tempo parado. São preferências de interface, por pessoa (a chave leva `ownerTag`),
 * guardadas só aqui; nada disso vai para o servidor nem guarda dado financeiro. A saída
 * por inatividade encerra a sessão de verdade (`POST /auth/logout`), não só esconde a tela.
 */
import { ownerTag } from "./start-screen";

/** Minutos parado até sair; 0 = nunca. Só estes valores valem: o que estiver salvo fora da lista vira 0. */
export const IDLE_CHOICES = [0, 5, 15, 30, 60] as const;
export type IdleMinutes = (typeof IDLE_CHOICES)[number];

export const IDLE_LABEL: Record<IdleMinutes, string> = {
  0: "Nunca",
  5: "5 minutos",
  15: "15 minutos",
  30: "30 minutos",
  60: "1 hora",
};

const HIDE_KEY = "carteira:hide-on-open";
const QUOTES_KEY = "carteira:quotes-on";
const IDLE_KEY = "carteira:idle-minutes";
const ACTIVITY_KEY = "carteira:last-activity";
const NOTICE_KEY = "carteira:idle-signed-out";

/** Com o armazenamento bloqueado (navegação privada), a preferência só não é lembrada. */
function attempt<T>(action: () => T, fallback: T): T {
  try {
    return action();
  } catch {
    return fallback;
  }
}

export function hideOnOpen(email: string): boolean {
  return attempt(() => localStorage.getItem(`${HIDE_KEY}:${ownerTag(email)}`) === "1", false);
}

export function saveHideOnOpen(email: string, on: boolean): void {
  attempt(() => localStorage.setItem(`${HIDE_KEY}:${ownerTag(email)}`, on ? "1" : "0"), undefined);
}

/** A pessoa ligou as cotações neste navegador: vale de novo quando ela, e só ela, entrar. */
export function quotesOn(email: string): boolean {
  return attempt(() => localStorage.getItem(`${QUOTES_KEY}:${ownerTag(email)}`) === "1", false);
}

export function saveQuotesOn(email: string, on: boolean): void {
  attempt(
    () => localStorage.setItem(`${QUOTES_KEY}:${ownerTag(email)}`, on ? "1" : "0"),
    undefined,
  );
}

export function idleMinutes(email: string): IdleMinutes {
  const saved = attempt(() => localStorage.getItem(`${IDLE_KEY}:${ownerTag(email)}`), null);
  return IDLE_CHOICES.find((minutes) => String(minutes) === saved) ?? 0;
}

export function saveIdleMinutes(email: string, minutes: IdleMinutes): void {
  attempt(() => localStorage.setItem(`${IDLE_KEY}:${ownerTag(email)}`, String(minutes)), undefined);
}

/** Parado há `minutes` ou mais; 0 desliga. Relógio que andou para trás nunca conta como parado. */
export function isIdle(lastActive: number, now: number, minutes: number): boolean {
  return minutes > 0 && now >= lastActive && now - lastActive >= minutes * 60_000;
}

/** Último uso em qualquer aba deste navegador (só um carimbo de hora): outra aba em uso mantém esta. */
export function sharedActivity(): number {
  const saved = Number(attempt(() => localStorage.getItem(ACTIVITY_KEY), null));
  return Number.isFinite(saved) ? saved : 0;
}

export function writeSharedActivity(now: number): void {
  attempt(() => localStorage.setItem(ACTIVITY_KEY, String(now)), undefined);
}

/** A saída foi por inatividade: a tela de entrada explica uma vez. */
export function markIdleSignOut(): void {
  attempt(() => sessionStorage.setItem(NOTICE_KEY, "1"), undefined);
}

export function idleNoticePending(): boolean {
  return attempt(() => sessionStorage.getItem(NOTICE_KEY) === "1", false);
}

export function clearIdleNotice(): void {
  attempt(() => sessionStorage.removeItem(NOTICE_KEY), undefined);
}
