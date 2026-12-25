"use client";

import { useState } from "react";

import { Card, CardHeader, Pulse } from "@/components/card";
import { LoadError } from "@/components/load-error";
import { BTN_SECONDARY, ROW_ACTION } from "@/components/ui";
import { inviteState, inviteUrl, when } from "@/lib/admin";
import * as api from "@/lib/api";

import { Result, SecretLink } from "./secret-link";
import { useAdminAction, useAdminResource } from "./use-admin-action";

/** Convites para alguém da família abrir uma conta. */
export function InvitesCard({ onLocked }: { onLocked: () => void }) {
  const { state, reload } = useAdminResource(api.adminInvites, onLocked);
  const { outcome, run, busy } = useAdminAction(onLocked);
  const [link, setLink] = useState("");
  const [now] = useState(() => new Date());

  return (
    <Card labelledBy="convites">
      <CardHeader
        id="convites"
        title="Convites"
        subtitle="Cada convite abre uma conta e vale 7 dias."
        action={
          <button
            type="button"
            disabled={busy}
            className={BTN_SECONDARY}
            onClick={() =>
              run(async () => {
                const { token } = await api.adminCreateInvite();
                setLink(inviteUrl(window.location.origin, token));
                await reload();
                return "";
              })
            }
          >
            Convidar alguém
          </button>
        }
      />
      {link && (
        <SecretLink
          url={link}
          label="Copiar convite"
          note="Envie só para quem você quer convidar."
        />
      )}
      <Result outcome={outcome} />
      {state.kind === "loading" && <Pulse label="Carregando os convites" className="h-16" />}
      {state.kind === "error" && <LoadError message={state.message} onRetry={reload} />}
      {state.kind === "ready" && state.data.length === 0 && (
        <p className="text-muted text-sm">Nenhum convite recente.</p>
      )}
      {state.kind === "ready" && state.data.length > 0 && (
        <ul className="divide-line flex flex-col divide-y">
          {state.data.map((invite) => {
            const situation = inviteState(invite, now);
            return (
              <li key={invite.code} className="flex items-center justify-between gap-3 py-2.5">
                <p className="text-sm">
                  <span className="font-medium">{situation.label}</span>
                  <span className="text-muted block">Criado em {when(invite.created_at)}</span>
                </p>
                {situation.pending && (
                  <button
                    type="button"
                    disabled={busy}
                    className={ROW_ACTION}
                    aria-label={`Cancelar o convite criado em ${when(invite.created_at)}`}
                    onClick={() =>
                      run(async () => {
                        await api.adminRevokeInvite(invite.code);
                        setLink("");
                        await reload();
                        return "Convite cancelado.";
                      })
                    }
                  >
                    Cancelar
                  </button>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </Card>
  );
}
