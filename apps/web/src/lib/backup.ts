/** Aviso de backup atrasado na visão geral. Sem pasta configurada, quem avisa é a Conta. */
import type { BackupStatus } from "./api";

const MAX_DAYS = 7;
const DAY_MS = 86_400_000;

export function backupWarning(status: BackupStatus, now: Date): string | null {
  if (!status.configured) return null;
  if (status.last_at === null) return "Nenhum backup foi encontrado na pasta configurada.";
  const days = Math.floor((now.getTime() - new Date(status.last_at).getTime()) / DAY_MS);
  return days > MAX_DAYS ? `O último backup foi há ${days} dias.` : null;
}
