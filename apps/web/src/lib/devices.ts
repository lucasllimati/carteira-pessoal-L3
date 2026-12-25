/** Textos da lista "Aparelhos conectados" (Conta). O nome vem da API, de uma lista fixa. */
import type { DeviceSession } from "./api";

const moment = new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeStyle: "short" });

export function deviceName(session: Pick<DeviceSession, "device">): string {
  return session.device ?? "Aparelho não identificado";
}

/** O uso é anotado no máximo uma vez por hora: o atual mostra "em uso agora", não a hora. */
export function lastUse(session: Pick<DeviceSession, "current" | "last_seen_at">): string {
  return session.current
    ? "Em uso agora"
    : `Último uso: ${moment.format(new Date(session.last_seen_at))}`;
}

export function signedInAt(session: Pick<DeviceSession, "created_at">): string {
  return `entrou em ${moment.format(new Date(session.created_at))}`;
}

export function revokedMessage(count: number): string {
  if (count === 0) return "Nenhum outro aparelho estava conectado.";
  return count === 1 ? "1 aparelho desconectado." : `${count} aparelhos desconectados.`;
}
