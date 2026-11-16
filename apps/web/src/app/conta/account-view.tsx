"use client";

import { useId, useState } from "react";

import { usePortfolio } from "@/components/portfolio-provider";
import { DELETE_CONFIRMATION, deleteConfirmationReady } from "@/lib/account";
import * as api from "@/lib/api";

type Outcome = { kind: "idle" } | { kind: "busy" } | { kind: "done" | "error"; message: string };

const BUTTON =
  "border-line bg-surface hover:bg-mist focus-visible:outline-petrol rounded-lg border px-4 py-2 text-sm font-medium focus-visible:outline-2 focus-visible:outline-offset-2 disabled:cursor-not-allowed disabled:opacity-60";
const INPUT =
  "border-line bg-bg focus-visible:outline-petrol w-full rounded-lg border px-3 py-2 text-base focus-visible:outline-2 sm:text-sm";

function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : "Erro inesperado.";
}

function revokedMessage(count: number): string {
  if (count === 0) return "Nenhum outro dispositivo estava conectado.";
  return count === 1 ? "1 dispositivo desconectado." : `${count} dispositivos desconectados.`;
}

// Safari/iOS e PWA abortam o download se o endereço do arquivo some logo após o clique.
const REVOKE_DOWNLOAD_AFTER_MS = 30_000;

function saveFile({ blob, fileName }: api.ExportedFile): void {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = fileName;
  link.hidden = true;
  document.body.append(link); // navegadores antigos ignoram clique em link fora da página
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), REVOKE_DOWNLOAD_AFTER_MS);
}

/** Região sempre presente: leitores de tela anunciam o sucesso e o erro quando aparecem. */
function Feedback({ outcome }: { outcome: Outcome }) {
  const message = outcome.kind === "done" || outcome.kind === "error" ? outcome.message : "";
  return (
    <p
      role="status"
      className={`text-sm empty:hidden ${outcome.kind === "error" ? "text-loss" : "text-gain"}`}
    >
      {message}
    </p>
  );
}

function Card({ children, danger = false }: { children: React.ReactNode; danger?: boolean }) {
  return (
    <section
      className={`bg-surface flex flex-col gap-3 rounded-2xl border p-5 sm:p-6 ${
        danger ? "border-loss/50" : "border-line"
      }`}
    >
      {children}
    </section>
  );
}

/** Chama uma ação da API; sessão expirada volta para o login pela moldura. */
function useAction() {
  const { retry } = usePortfolio();
  const [outcome, setOutcome] = useState<Outcome>({ kind: "idle" });
  const run = async (action: () => Promise<string>) => {
    setOutcome({ kind: "busy" });
    try {
      setOutcome({ kind: "done", message: await action() });
    } catch (error) {
      setOutcome({ kind: "error", message: messageOf(error) });
      if (error instanceof api.UnauthorizedError) await retry();
    }
  };
  return { outcome, run };
}

function ExportCard() {
  const { outcome, run } = useAction();
  return (
    <Card>
      <h2 className="text-lg font-semibold">Baixar meus dados</h2>
      <p className="text-muted text-sm">
        Um arquivo JSON com tudo o que a carteira guarda sobre você: conta, importações e
        lançamentos. Senhas e chaves de acesso nunca entram no arquivo.
      </p>
      <div className="flex flex-wrap items-center gap-3">
        <button
          type="button"
          className={BUTTON}
          disabled={outcome.kind === "busy"}
          onClick={() =>
            void run(async () => {
              saveFile(await api.exportData());
              return "Arquivo baixado.";
            })
          }
        >
          {outcome.kind === "busy" ? "Preparando o arquivo…" : "Baixar meus dados"}
        </button>
        <Feedback outcome={outcome} />
      </div>
    </Card>
  );
}

function SessionsCard() {
  const { outcome, run } = useAction();
  const id = useId();
  const [password, setPassword] = useState("");
  const busy = outcome.kind === "busy";

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (!password || busy) return;
    void run(async () => {
      const message = revokedMessage(await api.revokeOtherSessions(password));
      setPassword("");
      return message;
    });
  };

  return (
    <Card>
      <h2 className="text-lg font-semibold">Sair dos outros dispositivos</h2>
      <p className="text-muted text-sm">
        Encerra o acesso em todos os outros navegadores e celulares, como um aparelho perdido ou
        emprestado. Este aqui continua conectado. Pedimos a senha para que só você possa fazer isso.
      </p>
      <form onSubmit={submit} className="flex flex-col gap-3 sm:max-w-sm">
        <label htmlFor={`${id}-password`} className="text-sm font-medium">
          Senha atual
        </label>
        <input
          id={`${id}-password`}
          type="password"
          autoComplete="current-password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          className={INPUT}
        />
        <button type="submit" className={`${BUTTON} self-start`} disabled={!password || busy}>
          {busy ? "Desconectando…" : "Sair dos outros dispositivos"}
        </button>
        <Feedback outcome={outcome} />
      </form>
    </Card>
  );
}

function DeleteCard() {
  const { deleteAccount, retry } = usePortfolio();
  const id = useId();
  const [password, setPassword] = useState("");
  const [typed, setTyped] = useState("");
  const [outcome, setOutcome] = useState<Outcome>({ kind: "idle" });
  const ready = deleteConfirmationReady(password, typed) && outcome.kind !== "busy";

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!ready) return;
    setOutcome({ kind: "busy" });
    try {
      // Sucesso: a moldura troca para a tela de login; este componente desmonta.
      await deleteAccount(password, typed);
    } catch (error) {
      setOutcome({ kind: "error", message: messageOf(error) });
      if (error instanceof api.UnauthorizedError) await retry();
    }
  };

  return (
    <Card danger>
      <h2 className="text-loss text-lg font-semibold">Apagar minha conta</h2>
      <p className="text-muted text-sm">
        Apaga para sempre sua conta, suas importações e seus lançamentos, e desconecta todos os
        dispositivos. <strong className="text-ink">Não dá para desfazer.</strong> Se quiser guardar
        uma cópia, baixe seus dados antes.
      </p>
      <form onSubmit={(event) => void submit(event)} className="flex flex-col gap-3 sm:max-w-sm">
        <label htmlFor={`${id}-password`} className="text-sm font-medium">
          Senha atual
        </label>
        <input
          id={`${id}-password`}
          type="password"
          autoComplete="current-password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          className={INPUT}
        />
        <label htmlFor={`${id}-confirm`} className="text-sm font-medium">
          Para confirmar, digite <span className="font-mono">{DELETE_CONFIRMATION}</span>
        </label>
        <input
          id={`${id}-confirm`}
          type="text"
          autoComplete="off"
          autoCapitalize="characters"
          spellCheck={false}
          value={typed}
          onChange={(event) => setTyped(event.target.value)}
          className={INPUT}
        />
        <p id={`${id}-hint`} className="text-muted text-xs">
          O botão libera quando a senha e a palavra {DELETE_CONFIRMATION} estão preenchidas.
        </p>
        <button
          type="submit"
          disabled={!ready}
          aria-describedby={`${id}-hint`}
          className="border-loss text-loss hover:bg-loss/10 focus-visible:outline-loss mt-1 self-start rounded-lg border px-4 py-2 text-sm font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {outcome.kind === "busy" ? "Apagando…" : "Apagar minha conta para sempre"}
        </button>
        <Feedback outcome={outcome} />
      </form>
    </Card>
  );
}

/** Conta e privacidade (LGPD): exportar, sair dos outros dispositivos e apagar a conta. */
export function AccountView() {
  const { session } = usePortfolio();
  return (
    <div className="flex max-w-2xl flex-col gap-5">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Conta e privacidade</h1>
        {session.kind === "signed-in" && (
          <p className="text-muted mt-1">Conectado como {session.account.email}</p>
        )}
      </div>
      <ExportCard />
      <SessionsCard />
      <DeleteCard />
    </div>
  );
}
