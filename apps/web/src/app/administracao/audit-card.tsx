"use client";

import { useState } from "react";

import { Card, CardHeader, Skeleton } from "@/components/card";
import { LoadError } from "@/components/load-error";
import { BTN_SECONDARY } from "@/components/ui";
import { activityLabel } from "@/lib/activity-labels";
import { when } from "@/lib/admin";
import * as api from "@/lib/api";

import { useAdminResource } from "./use-admin-action";

const FIRST = 10;

/** Entradas, senhas e aparelhos de todas as contas. Nada de carteira ou finanças. */
export function AuditCard({ onLocked }: { onLocked: () => void }) {
  const { state, reload } = useAdminResource(api.adminAudit, onLocked);
  const [all, setAll] = useState(false);
  if (state.kind === "loading") return <Skeleton label="Carregando os acessos" className="h-56" />;
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  const shown = all ? state.data : state.data.slice(0, FIRST);
  return (
    <Card labelledBy="acessos">
      <CardHeader
        id="acessos"
        title="Últimos acessos"
        subtitle="Senhas, códigos e aparelhos de todas as contas. Um item que ninguém reconhece merece atenção."
      />
      <ul className="divide-line flex flex-col divide-y">
        {shown.map((event, index) => (
          <li
            key={`${event.created_at}-${index}`}
            className="flex flex-wrap items-baseline justify-between gap-x-4 py-2.5 text-sm"
          >
            <span className="min-w-0">
              <span className="font-medium">{activityLabel(event.action)}</span>
              <span className="text-muted block break-all">{event.email}</span>
            </span>
            <time dateTime={event.created_at} className="text-muted tabular-nums">
              {when(event.created_at)}
            </time>
          </li>
        ))}
      </ul>
      {state.data.length > FIRST && !all && (
        <button
          type="button"
          onClick={() => setAll(true)}
          className={`${BTN_SECONDARY} self-start`}
        >
          Mostrar os {state.data.length}
        </button>
      )}
    </Card>
  );
}
