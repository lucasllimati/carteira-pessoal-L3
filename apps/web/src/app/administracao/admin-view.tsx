"use client";

import Link from "next/link";
import { useCallback, useEffect, useId, useState } from "react";

import { Card, CardHeader, Skeleton } from "@/components/card";
import { LoadError } from "@/components/load-error";
import { PasswordInput } from "@/components/password-input";
import { usePortfolio } from "@/components/portfolio-provider";
import { BTN_PRIMARY, BTN_SECONDARY, CARD, FIELD, LABEL } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { moveTab } from "@/lib/tabs";

import { AuditCard } from "./audit-card";
import { HealthCard } from "./health-card";
import { InvitesCard } from "./invites-card";
import {
  DatabaseCard,
  ErrorsCard,
  JobsCard,
  RequestsCard,
  SourcesCard,
  StatusCard,
} from "./monitor-cards";
import { PeopleCard } from "./people-card";
import { useAdminResource } from "./use-admin-action";

const clock = new Intl.DateTimeFormat("pt-BR", { timeStyle: "short" });

/** Tela de quem cuida do servidor (ADR 0033). Trancada até a senha e o código. */
export function AdminView() {
  const { session } = usePortfolio();
  const account = session.kind === "signed-in" ? session.account : null;
  return (
    <>
      <h1 className="sr-only">Administração</h1>
      {!account?.admin ? <NotForYou /> : !account.two_factor ? <NeedsTwoFactor /> : <Gate />}
    </>
  );
}

function NotForYou() {
  return (
    <Card>
      <CardHeader title="Esta tela é de quem cuida do servidor" />
      <Link href="/" className={`${BTN_SECONDARY} self-start`}>
        Voltar ao início
      </Link>
    </Card>
  );
}

function NeedsTwoFactor() {
  return (
    <Card>
      <CardHeader
        title="Ligue a verificação em duas etapas"
        subtitle="A Administração só abre em contas protegidas por senha e código."
      />
      <Link href="/conta?aba=seguranca" className={`${BTN_PRIMARY} self-start`}>
        Ligar agora
      </Link>
    </Card>
  );
}

function Gate() {
  const { state, reload } = useResource(api.adminAccess);
  const [until, setUntil] = useState<string | null | undefined>(undefined);
  const current =
    until !== undefined ? until : state.kind === "ready" ? state.data.unlocked_until : null;
  const lock = useCallback(() => setUntil(null), []);

  // Venceu com a tela aberta: tranca sozinha, sem esperar o próximo clique falhar.
  useEffect(() => {
    if (!current) return;
    const left = new Date(current).getTime() - Date.now();
    const timer = window.setTimeout(lock, Math.max(left, 0));
    return () => window.clearTimeout(timer);
  }, [current, lock]);

  if (state.kind === "loading")
    return <Skeleton label="Abrindo a Administração" className="h-64" />;
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  if (!current) return <UnlockForm onUnlocked={setUntil} />;
  return <Panels until={current} onLocked={lock} />;
}

export function UnlockForm({ onUnlocked }: { onUnlocked: (until: string | null) => void }) {
  const { retry } = usePortfolio();
  const id = useId();
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      onUnlocked((await api.adminUnlock(password, code.trim())).unlocked_until);
    } catch (reason) {
      if (reason instanceof api.UnauthorizedError) return void retry();
      setError(reason instanceof Error ? reason.message : "Erro inesperado.");
      setCode("");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className={`${CARD} mx-auto w-full max-w-md`}>
      <CardHeader
        title="Confirme que é você"
        subtitle="Aqui dá para gerar links de senha e desconectar pessoas. A tela fica aberta por 15 minutos."
      />
      <label htmlFor={`${id}-senha`} className={LABEL}>
        Sua senha
        <PasswordInput
          id={`${id}-senha`}
          autoComplete="current-password"
          maxLength={256}
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          className={FIELD}
        />
      </label>
      <label htmlFor={`${id}-codigo`} className={LABEL}>
        Código do aplicativo (ou de recuperação)
        <input
          id={`${id}-codigo`}
          autoComplete="one-time-code"
          spellCheck={false}
          maxLength={11}
          value={code}
          onChange={(event) => setCode(event.target.value)}
          className={FIELD}
        />
      </label>
      <p role="alert" className="text-loss text-sm empty:hidden">
        {error}
      </p>
      <button type="submit" disabled={busy || !password || !code.trim()} className={BTN_PRIMARY}>
        {busy ? "Abrindo…" : "Abrir a Administração"}
      </button>
    </form>
  );
}

const TABS = [
  { value: "saude", label: "Saúde" },
  { value: "requisicoes", label: "Requisições" },
  { value: "fontes", label: "Fontes e tarefas" },
  { value: "pessoas", label: "Pessoas" },
  { value: "acessos", label: "Acessos" },
] as const;
type Tab = (typeof TABS)[number]["value"];
const REFRESH_MS = 30_000;

/** Os números da central, lidos de novo a cada 30 s com a página à vista. */
function Monitor({ tab, onLocked }: { tab: Tab; onLocked: () => void }) {
  const { state, reload } = useAdminResource(api.adminMonitor, onLocked);
  useEffect(() => {
    const timer = window.setInterval(() => {
      if (!document.hidden) void reload();
    }, REFRESH_MS);
    return () => window.clearInterval(timer);
  }, [reload]);
  if (state.kind === "loading") return <Skeleton label="Lendo o servidor" className="h-72" />;
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  const monitor = state.data;
  if (tab === "requisicoes")
    return (
      <>
        <RequestsCard monitor={monitor} />
        <ErrorsCard monitor={monitor} />
      </>
    );
  if (tab === "fontes")
    return (
      <>
        <SourcesCard monitor={monitor} onLocked={onLocked} onChanged={reload} />
        <JobsCard monitor={monitor} onLocked={onLocked} onChanged={reload} />
      </>
    );
  return (
    <div className="grid items-start gap-6 lg:grid-cols-2">
      <StatusCard monitor={monitor} />
      <HealthCard onLocked={onLocked} />
      <DatabaseCard monitor={monitor} />
    </div>
  );
}

function Panels({ until, onLocked }: { until: string; onLocked: () => void }) {
  const [tab, setTab] = useState<Tab>("saude");
  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-muted text-sm">
          Aberta até {clock.format(new Date(until))}. Daqui você não vê a carteira nem as finanças
          de ninguém.
        </p>
        <button
          type="button"
          onClick={() => {
            onLocked();
            void api.adminLock().catch(() => undefined); // vencida, já está trancada
          }}
          className={BTN_SECONDARY}
        >
          Trancar agora
        </button>
      </div>
      <div
        role="tablist"
        aria-label="Partes da Administração"
        className="bg-mist flex max-w-full gap-1 self-start overflow-x-auto rounded-full p-1 text-sm font-medium"
      >
        {TABS.map((option) => (
          <button
            key={option.value}
            type="button"
            role="tab"
            id={`aba-${option.value}`}
            aria-controls="painel-administracao"
            aria-selected={tab === option.value}
            tabIndex={tab === option.value ? 0 : -1}
            onKeyDown={(event) => {
              const next = moveTab(
                TABS.map((t) => t.value),
                tab,
                event.key,
              );
              if (next === null) return;
              event.preventDefault();
              setTab(next);
              document.getElementById(`aba-${next}`)?.focus();
            }}
            onClick={() => setTab(option.value)}
            className={`focus-visible:outline-brand shrink-0 rounded-full px-4 py-1.5 focus-visible:outline-2 focus-visible:-outline-offset-2 ${
              tab === option.value ? "bg-accent text-on-accent" : "text-muted hover:text-ink"
            }`}
          >
            {option.label}
          </button>
        ))}
      </div>
      <div
        role="tabpanel"
        id="painel-administracao"
        aria-labelledby={`aba-${tab}`}
        className="flex flex-col gap-6"
      >
        {tab === "pessoas" ? (
          <>
            <PeopleCard onLocked={onLocked} />
            <InvitesCard onLocked={onLocked} />
          </>
        ) : tab === "acessos" ? (
          <AuditCard onLocked={onLocked} />
        ) : (
          <Monitor tab={tab} onLocked={onLocked} />
        )}
      </div>
    </div>
  );
}
