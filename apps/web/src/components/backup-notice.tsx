"use client";

import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { backupWarning } from "@/lib/backup";

/**
 * Faixa na visão geral quando a cópia de segurança está atrasada. Falha ao ler: nada.
 * Não traz o comando do administrador: a faixa aparece para toda a família, e o passo a
 * passo de quem cuida do computador está em `docs/runbooks/backup-restore.md`.
 */
export function BackupNotice() {
  const status = useResource(api.getBackupStatus);
  const warning =
    status.state.kind === "ready" ? backupWarning(status.state.data, new Date()) : null;
  if (warning === null) return null;
  return (
    <p role="status" className="bg-warn-bg text-warn-ink rounded-2xl p-4 text-sm">
      <strong>Backup atrasado.</strong> {warning} Avise quem cuida do computador.
    </p>
  );
}
