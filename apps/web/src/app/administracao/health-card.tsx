"use client";

import { useState } from "react";

import { Card, CardHeader, Skeleton } from "@/components/card";
import { LoadError } from "@/components/load-error";
import { BTN_SECONDARY } from "@/components/ui";
import { type Check, healthChecks } from "@/lib/admin";
import * as api from "@/lib/api";

import { Result } from "./secret-link";
import { useAdminAction, useAdminResource } from "./use-admin-action";

/** O que está certo e o que falta no servidor, com o botão de backup. */
export function HealthCard({ onLocked }: { onLocked: () => void }) {
  const { state, reload } = useAdminResource(api.adminHealth, onLocked);
  const { outcome, run, busy } = useAdminAction(onLocked);
  const [now] = useState(() => new Date());
  if (state.kind === "loading") return <Skeleton label="Verificando o servidor" className="h-72" />;
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  const canBackUp = state.data.backup_configured && state.data.backup_encrypted;
  return (
    <Card labelledBy="saude">
      <CardHeader
        id="saude"
        title="Servidor"
        subtitle={`Versão ${state.data.version}`}
        action={
          canBackUp && (
            <button
              type="button"
              disabled={busy}
              className={BTN_SECONDARY}
              onClick={() =>
                run(async () => {
                  const done = await api.adminBackup();
                  await reload();
                  return done.copied === false
                    ? "Backup feito, mas a segunda cópia falhou. O outro disco está ligado?"
                    : "Backup feito.";
                })
              }
            >
              {busy ? "Fazendo…" : "Fazer backup agora"}
            </button>
          )
        }
      />
      <Result outcome={outcome} />
      <CheckList checks={healthChecks(state.data, now)} />
    </Card>
  );
}

export function CheckList({ checks }: { checks: Check[] }) {
  return (
    <ul className="divide-line flex flex-col divide-y">
      {checks.map((check) => (
        <li key={check.label} className="flex items-start gap-3 py-2.5 text-sm">
          <span
            className={`mt-0.5 w-20 shrink-0 rounded-full px-2 py-0.5 text-center text-xs font-semibold ${
              check.ok ? "bg-mist text-gain" : "bg-warn-bg text-warn-ink"
            }`}
          >
            {check.ok ? "Certo" : "Resolver"}
          </span>
          <span>
            <span className="font-medium">{check.label}</span>
            <span className="text-muted block">{check.detail}</span>
          </span>
        </li>
      ))}
    </ul>
  );
}
