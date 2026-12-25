"use client";

import { useState } from "react";

import { Card, CardHeader, Skeleton } from "@/components/card";
import { useConfirm } from "@/components/confirm-dialog";
import { LoadError } from "@/components/load-error";
import { ROW_ACTION } from "@/components/ui";
import { entersWith, resetUrl, when } from "@/lib/admin";
import * as api from "@/lib/api";
import { count } from "@/lib/plural";

import { Result, SecretLink } from "./secret-link";
import { useAdminAction, useAdminResource } from "./use-admin-action";

/** Quem tem conta e como entra. Ajuda quem esqueceu a senha ou perdeu o celular. */
export function PeopleCard({ onLocked }: { onLocked: () => void }) {
  const { state, reload } = useAdminResource(api.adminPeople, onLocked);
  if (state.kind === "loading") return <Skeleton label="Carregando as pessoas" className="h-56" />;
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  return (
    <Card labelledBy="pessoas">
      <CardHeader
        id="pessoas"
        title="Pessoas"
        subtitle="Antes de ajudar alguém a entrar, confirme por voz ou pessoalmente que o pedido é mesmo dela."
      />
      <ul className="divide-line flex flex-col divide-y">
        {state.data.map((person) => (
          <PersonItem key={person.id} person={person} onChanged={reload} onLocked={onLocked} />
        ))}
      </ul>
    </Card>
  );
}

export function PersonItem({
  person,
  onChanged,
  onLocked,
}: {
  person: api.AdminPerson;
  onChanged: () => Promise<void>;
  onLocked: () => void;
}) {
  const ask = useConfirm();
  const { outcome, run, busy } = useAdminAction(onLocked);
  const [link, setLink] = useState("");
  const [last] = person.devices;

  const act = async (
    question: string,
    options: { title: string; confirmLabel: string },
    action: () => Promise<string>,
  ) => {
    if (!(await ask(question, options))) return;
    setLink("");
    await run(async () => {
      const message = await action();
      await onChanged();
      return message;
    });
  };

  return (
    <li className="flex flex-col gap-3 py-4 first:pt-0 last:pb-0">
      <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3">
        <div className="min-w-0">
          <p className="font-medium break-all">
            {person.email}
            {person.admin && (
              <span className="bg-mist ml-2 rounded-full px-2 py-0.5 text-xs font-medium">
                Administra
              </span>
            )}
          </p>
          <p className="text-muted text-sm">
            {entersWith(person)} ·{" "}
            {last
              ? `${count(person.devices.length, "aparelho conectado", "aparelhos conectados")}, último uso ${when(last.last_seen_at)}`
              : "nenhum aparelho conectado"}
          </p>
        </div>
        {!person.admin && (
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              disabled={busy}
              className={ROW_ACTION}
              onClick={() =>
                act(
                  `Gerar um link para ${person.email} criar outra senha? Ele vale 30 minutos e uma vez só.`,
                  { title: "Link de senha", confirmLabel: "Gerar link" },
                  async () => {
                    const { token } = await api.adminResetLink(person.id);
                    setLink(resetUrl(window.location.origin, token));
                    return "";
                  },
                )
              }
            >
              Esqueceu a senha
            </button>
            {person.two_factor && (
              <button
                type="button"
                disabled={busy}
                className={ROW_ACTION}
                onClick={() =>
                  act(
                    `Desligar a verificação em duas etapas de ${person.email}? A conta fica só com a senha e sai de todos os aparelhos, até a pessoa ligar de novo.`,
                    { title: "Perdeu o celular", confirmLabel: "Desligar a verificação" },
                    async () => {
                      await api.adminDisableTwoFactor(person.id);
                      return "Verificação desligada. Peça para a pessoa ligar de novo ao entrar.";
                    },
                  )
                }
              >
                Perdeu o celular
              </button>
            )}
            {last && (
              <button
                type="button"
                disabled={busy}
                className={ROW_ACTION}
                onClick={() =>
                  act(
                    `Desconectar todos os aparelhos de ${person.email}? Nada é apagado: a pessoa só entra de novo.`,
                    { title: "Desconectar aparelhos", confirmLabel: "Desconectar" },
                    async () => {
                      const { ended } = await api.adminEndSessions(person.id);
                      return `${count(ended, "aparelho desconectado", "aparelhos desconectados")}.`;
                    },
                  )
                }
              >
                Desconectar aparelhos
              </button>
            )}
          </div>
        )}
      </div>
      {person.admin && (
        <p className="text-muted text-sm">
          A senha e a verificação de quem administra mudam em Conta ou por comando no servidor.
        </p>
      )}
      {link && (
        <SecretLink
          url={link}
          label="Copiar link de senha"
          note={`Envie só para ${person.email}, por um canal de confiança.`}
        />
      )}
      <Result outcome={outcome} />
    </li>
  );
}
