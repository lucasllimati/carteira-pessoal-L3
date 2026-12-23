import { ownerTag } from "./start-screen";

/**
 * Faixa "Proteja sua conta": aparece enquanto a verificação em duas etapas está desligada,
 * porque só ela barra quem descobrir a senha. A chave de acesso (passkey) não conta: ela
 * deixa entrar sem digitar a senha, mas a senha continua valendo (ADR 0022). "Agora não" a
 * esconde por alguns dias neste navegador; depois ela volta, porque a proteção continua
 * faltando.
 */
export const SECURITY_NOTICE_SNOOZE_DAYS = 7;

const KEY = "carteira:security-notice";
const DAY_MS = 24 * 60 * 60 * 1000;

/** Sem a verificação em duas etapas, só a senha protege a conta. */
export function needsSecurityNotice(status: { twoFactor: boolean }): boolean {
  return !status.twoFactor;
}

/** A pessoa disse "Agora não" há menos de `SECURITY_NOTICE_SNOOZE_DAYS` dias. */
export function isSnoozed(savedAt: string | null, now: Date): boolean {
  if (!savedAt) return false;
  const saved = new Date(savedAt).getTime();
  if (Number.isNaN(saved)) return false;
  // Relógio mexido para trás: não esconde para sempre.
  const age = now.getTime() - saved;
  return age >= 0 && age < SECURITY_NOTICE_SNOOZE_DAYS * DAY_MS;
}

/** Com o armazenamento bloqueado (navegação privada), a faixa só não é lembrada. */
function attempt<T>(action: () => T, fallback: T): T {
  try {
    return action();
  } catch {
    return fallback;
  }
}

/** A chave leva o resumo do e-mail: no mesmo navegador, "agora não" é de cada pessoa. */
export const snoozeKey = (email: string) => `${KEY}:${ownerTag(email)}`;

export function readSnooze(email: string): string | null {
  return attempt(() => localStorage.getItem(snoozeKey(email)), null);
}

export function saveSnooze(email: string, now: Date): void {
  attempt(() => localStorage.setItem(snoozeKey(email), now.toISOString()), undefined);
}
