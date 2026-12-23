"use client";

import { useId, useState } from "react";

import { usePortfolio } from "@/components/portfolio-provider";
import { LoadError } from "@/components/load-error";
import { PasswordInput } from "@/components/password-input";
import { useResource } from "@/components/use-resource";
import { DELETE_CONFIRMATION, deleteConfirmationReady } from "@/lib/account";
import * as api from "@/lib/api";
import { saveFile } from "@/lib/save-file";
import { MIN_PASSWORD_LENGTH, newPasswordError } from "@/lib/credentials";

import { StartScreenPicker } from "@/components/start-screen";
import { ThemePicker } from "@/components/theme-picker";

import { PasskeysCard } from "./passkeys-card";
import { TwoFactorCard } from "./two-factor-card";
import { BTN_DANGER, BTN_SECONDARY } from "@/components/ui";
import { Pulse } from "@/components/card";

type Outcome = { kind: "idle" } | { kind: "busy" } | { kind: "done" | "error"; message: string };

const INPUT =
  "border-line bg-bg focus-visible:outline-brand w-full rounded-xl border px-3.5 py-2.5 text-base focus-visible:outline-2 sm:text-sm";

function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : "Erro inesperado.";
}

function revokedMessage(count: number): string {
  if (count === 0) return "Nenhum outro dispositivo estava conectado.";
  return count === 1 ? "1 dispositivo desconectado." : `${count} dispositivos desconectados.`;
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

/** Campo do código do 2FA, mostrado só quando a verificação em duas etapas está ligada. */
function CodeField({
  id,
  value,
  onChange,
}: {
  id: string;
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <>
      <label htmlFor={id} className="text-sm font-medium">
        Código do aplicativo (ou de recuperação)
      </label>
      <input
        id={id}
        autoComplete="one-time-code"
        spellCheck={false}
        maxLength={11}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className={`${INPUT} sm:max-w-48`}
      />
    </>
  );
}

function Card({ children, danger = false }: { children: React.ReactNode; danger?: boolean }) {
  return (
    <section
      className={`bg-surface flex flex-col gap-3 rounded-2xl border p-5 sm:p-6 ${
        danger ? "border-loss/50" : "border-transparent"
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

function ExportCard({ askCode }: { askCode: boolean }) {
  const { outcome, run } = useAction();
  const id = useId();
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const busy = outcome.kind === "busy";
  const ready = password.length > 0 && (!askCode || code.trim().length > 0);

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (!ready || busy) return;
    void run(async () => {
      saveFile(await api.exportData(password, askCode ? code : undefined));
      setPassword("");
      setCode("");
      return "Arquivo baixado.";
    });
  };

  return (
    <Card>
      <h2 className="font-display text-lg font-semibold">Baixar meus dados</h2>
      <p className="text-muted text-sm">
        Um arquivo JSON com tudo o que a carteira guarda sobre você: conta, importações,
        lançamentos, eventos, proventos, renda fixa e outros, reserva, classes, metas e atividade.
        Senhas e chaves de acesso nunca entram no arquivo. Pedimos a senha
        {askCode ? " e um código" : ""} para que só você possa baixar.
      </p>
      <form onSubmit={submit} className="flex flex-col gap-3 sm:max-w-sm">
        <label htmlFor={`${id}-password`} className="text-sm font-medium">
          Senha atual
        </label>
        <PasswordInput
          id={`${id}-password`}
          autoComplete="current-password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          className={INPUT}
        />
        {askCode && <CodeField id={`${id}-code`} value={code} onChange={setCode} />}
        <button type="submit" className={`${BTN_SECONDARY} self-start`} disabled={!ready || busy}>
          {busy ? "Preparando o arquivo…" : "Baixar meus dados"}
        </button>
        <Feedback outcome={outcome} />
      </form>
    </Card>
  );
}

function SessionsCard({ askCode }: { askCode: boolean }) {
  const { outcome, run } = useAction();
  const id = useId();
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const busy = outcome.kind === "busy";
  const ready = password.length > 0 && (!askCode || code.trim().length > 0);

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (!ready || busy) return;
    void run(async () => {
      const message = revokedMessage(
        await api.revokeOtherSessions(password, askCode ? code : undefined),
      );
      setPassword("");
      setCode("");
      return message;
    });
  };

  return (
    <Card>
      <h2 className="font-display text-lg font-semibold">Sair dos outros dispositivos</h2>
      <p className="text-muted text-sm">
        Encerra o acesso em todos os outros navegadores e celulares, como um aparelho perdido ou
        emprestado. Este aqui continua conectado. Pedimos a senha
        {askCode ? " e um código" : ""} para que só você possa fazer isso.
      </p>
      <form onSubmit={submit} className="flex flex-col gap-3 sm:max-w-sm">
        <label htmlFor={`${id}-password`} className="text-sm font-medium">
          Senha atual
        </label>
        <PasswordInput
          id={`${id}-password`}
          autoComplete="current-password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          className={INPUT}
        />
        {askCode && <CodeField id={`${id}-code`} value={code} onChange={setCode} />}
        <button type="submit" className={`${BTN_SECONDARY} self-start`} disabled={!ready || busy}>
          {busy ? "Desconectando…" : "Sair dos outros dispositivos"}
        </button>
        <Feedback outcome={outcome} />
      </form>
    </Card>
  );
}

function PasswordCard({ askCode }: { askCode: boolean }) {
  const { outcome, run } = useAction();
  const id = useId();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [code, setCode] = useState("");
  const [touched, setTouched] = useState(false);
  const busy = outcome.kind === "busy";
  // Uma mensagem por vez, na ordem dos campos: o botão nunca falha em silêncio.
  const problem = !current
    ? "Informe a senha atual."
    : (newPasswordError(next, confirmation, current) ??
      (askCode && !code.trim() ? "Informe o código do aplicativo." : null));
  const ready = problem === null;

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    setTouched(true);
    if (!ready || busy) return;
    void run(async () => {
      await api.changePassword(current, next, askCode ? code : undefined);
      setCurrent("");
      setNext("");
      setConfirmation("");
      setCode("");
      setTouched(false);
      return "Senha trocada. Os outros aparelhos foram desconectados; este continua conectado.";
    });
  };

  return (
    <Card>
      <h2 className="font-display text-lg font-semibold">Trocar senha</h2>
      <p className="text-muted text-sm">
        Depois da troca, os outros navegadores e celulares saem e precisam entrar com a senha nova.
      </p>
      <form onSubmit={submit} className="flex flex-col gap-3 sm:max-w-sm" noValidate>
        <label htmlFor={`${id}-current`} className="text-sm font-medium">
          Senha atual
        </label>
        <PasswordInput
          id={`${id}-current`}
          autoComplete="current-password"
          value={current}
          onChange={(event) => setCurrent(event.target.value)}
          className={INPUT}
        />
        <label htmlFor={`${id}-next`} className="text-sm font-medium">
          Senha nova
        </label>
        <PasswordInput
          id={`${id}-next`}
          autoComplete="new-password"
          minLength={MIN_PASSWORD_LENGTH}
          value={next}
          onChange={(event) => setNext(event.target.value)}
          aria-describedby={`${id}-hint`}
          className={INPUT}
        />
        <span id={`${id}-hint`} className="text-muted text-xs">
          Pelo menos {MIN_PASSWORD_LENGTH} caracteres. Uma frase com várias palavras é mais segura e
          fácil de lembrar.
        </span>
        <label htmlFor={`${id}-confirm`} className="text-sm font-medium">
          Repita a senha nova
        </label>
        <PasswordInput
          id={`${id}-confirm`}
          autoComplete="new-password"
          value={confirmation}
          onChange={(event) => setConfirmation(event.target.value)}
          className={INPUT}
        />
        {askCode && <CodeField id={`${id}-code`} value={code} onChange={setCode} />}
        {touched && problem && (
          <p role="alert" className="text-loss text-sm">
            {problem}
          </p>
        )}
        <button type="submit" className={`${BTN_SECONDARY} self-start`} disabled={busy}>
          {busy ? "Trocando…" : "Trocar senha"}
        </button>
        <Feedback outcome={outcome} />
      </form>
    </Card>
  );
}

function DeleteCard({ askCode }: { askCode: boolean }) {
  const { deleteAccount, retry } = usePortfolio();
  const id = useId();
  const [password, setPassword] = useState("");
  const [typed, setTyped] = useState("");
  const [code, setCode] = useState("");
  const [outcome, setOutcome] = useState<Outcome>({ kind: "idle" });
  const ready =
    deleteConfirmationReady(password, typed, askCode ? { code } : undefined) &&
    outcome.kind !== "busy";

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!ready) return;
    setOutcome({ kind: "busy" });
    try {
      // Sucesso: a moldura troca para a tela de login; este componente desmonta.
      await deleteAccount(password, typed, askCode ? code : undefined);
    } catch (error) {
      setOutcome({ kind: "error", message: messageOf(error) });
      if (error instanceof api.UnauthorizedError) await retry();
    }
  };

  return (
    <Card danger>
      <h2 className="text-loss font-display text-lg font-semibold">Apagar minha conta</h2>
      <p className="text-muted text-sm">
        Apaga para sempre sua conta e tudo o que está nela (importações, lançamentos, proventos,
        renda fixa e outros, reserva, metas e atividade), e desconecta todos os dispositivos.{" "}
        <strong className="text-ink">Não dá para desfazer.</strong> Se quiser guardar uma cópia,
        baixe seus dados antes.
      </p>
      <form onSubmit={(event) => void submit(event)} className="flex flex-col gap-3 sm:max-w-sm">
        <label htmlFor={`${id}-password`} className="text-sm font-medium">
          Senha atual
        </label>
        <PasswordInput
          id={`${id}-password`}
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
        {askCode && <CodeField id={`${id}-code`} value={code} onChange={setCode} />}
        <p id={`${id}-hint`} className="text-muted text-xs">
          O botão libera quando a senha{askCode ? ", o código" : ""} e a palavra{" "}
          {DELETE_CONFIRMATION} estão preenchidos.
        </p>
        <button
          type="submit"
          disabled={!ready}
          aria-describedby={`${id}-hint`}
          className={`${BTN_DANGER} mt-1 self-start disabled:cursor-not-allowed`}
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
  const twoFactor = useResource(api.getTwoFactor);
  // Com o 2FA ligado, sair dos outros dispositivos e apagar a conta pedem também o código.
  const askCode = twoFactor.state.kind === "ready" && twoFactor.state.data.enabled;
  return (
    <div className="flex max-w-2xl flex-col gap-5">
      <div>
        <h1 className="sr-only">Conta e privacidade</h1>
        {session.kind === "signed-in" && (
          <p className="text-muted">Conectado como {session.account.email}</p>
        )}
      </div>
      <ThemePicker />
      <StartScreenPicker />
      <ActivityCard />
      <TwoFactorCard state={twoFactor.state} reload={twoFactor.reload} />
      <PasskeysCard askCode={askCode} />
      <ExportCard askCode={askCode} />
      <PasswordCard askCode={askCode} />
      <SessionsCard askCode={askCode} />
      <DeleteCard askCode={askCode} />
    </div>
  );
}

const ACTION_LABEL: Record<string, string> = {
  "import.created": "Importação",
  "import.restored": "Linhas excluídas trazidas de volta",
  "import.rights_added": "Direitos de subscrição trazidos de um extrato já importado",
  "import.deleted": "Importação desfeita",
  "trade.created": "Lançamento adicionado",
  "trade.updated": "Lançamento editado",
  "trade.deleted": "Lançamento excluído",
  "trades.exported": "Planilha da carteira baixada",
  "account.exported": "Dados da conta baixados",
  "trades.sheet_applied": "Carteira atualizada pela planilha",
  "income.created": "Provento registrado",
  "income.updated": "Provento corrigido",
  "income.deleted": "Provento excluído",
  "income.history_applied": "Proventos acertados pelo Yahoo",
  "asset.class_changed": "Classe alterada",
  "asset.class_reset": "Classe sugerida de volta",
  "targets.updated": "Metas atualizadas",
  "targets.tickers_updated": "Metas por ativo atualizadas",
  "asset.ceiling_set": "Preço teto definido",
  "asset.ceiling_cleared": "Preço teto removido",
  "asset.settings_dropped": "Ativo saiu da carteira",
  "asset.goals_set": "Meta por ativo definida",
  "asset.goals_cleared": "Meta por ativo removida",
  "asset.goals_dropped": "Metas de ativo que saiu da carteira",
  "watchlist.saved": "Lista de acompanhamento atualizada",
  "watchlist.removed": "Saiu da lista de acompanhamento",
  "sessions.revoked": "Outros dispositivos desconectados",
  "holding.created": "Investimento cadastrado",
  "holding.updated": "Investimento editado",
  "holding.deleted": "Investimento excluído",
  "holding.entry_added": "Movimento registrado",
  "holding.entry_deleted": "Movimento excluído",
  "reserve.goal_set": "Meta da reserva definida",
  "objective.saved": "Objetivo salvo",
  "lending_note.imported": "Notas de aluguel enviadas",
  "lending_note.deleted": "Contrato de aluguel apagado",
  "finance.transaction_marked": "Etiquetas ou conferência",
  "objective.deleted": "Objetivo apagado",
  "reserve.goal_deleted": "Meta da reserva removida",
  "event.created": "Evento lançado",
  "event.updated": "Evento editado",
  "event.cost_set": "Custo do evento informado",
  "event.deleted": "Evento excluído",
  "2fa.enabled": "Verificação em duas etapas ligada",
  "2fa.disabled": "Verificação em duas etapas desligada",
  "2fa.recovery_codes": "Novos códigos de recuperação",
  "2fa.recovery_used": "Entrada com código de recuperação",
  "2fa.code_failed": "Senha certa, mas código errado no login",
  "passkey.added": "Passkey cadastrada",
  "passkey.renamed": "Passkey renomeada",
  "passkey.removed": "Passkey removida",
  "passkey.login": "Entrada com passkey",
  "passkey.refused": "Passkey recusada no login",
  "passkey.cloned": "Passkey recusada: possível cópia",
  "share.granted": "Carteira compartilhada",
  "share.received": "Carteira compartilhada com você",
  "share.viewed": "Carteira compartilhada aberta",
  "share.revoked": "Acesso retirado",
  "share.ended": "Acesso encerrado",
  "share.left": "Saída de uma carteira compartilhada",
  "tax.opening_losses": "Prejuízo inicial do IR atualizado",
};

const activityTime = new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeStyle: "short" });

/** O que mudou na conta (auditoria): útil quando a família divide o computador. */
function ActivityCard() {
  const { state, reload } = useResource(api.getActivity);
  return (
    <Card>
      <h2 className="font-display text-lg font-semibold">Atividade recente</h2>
      <p className="text-muted text-sm">
        O que mudou na sua conta e quando. Valores nunca aparecem aqui.
      </p>
      {state.kind === "loading" && (
        <Pulse label="Carregando a atividade recente…" className="bg-mist h-24 rounded-xl" />
      )}
      {state.kind === "error" && (
        <LoadError message={state.message} onRetry={reload} className="bg-mist" />
      )}
      {state.kind === "ready" &&
        (state.data.length === 0 ? (
          <p className="text-muted text-sm">Nada ainda.</p>
        ) : (
          <ol className="divide-line -my-1 divide-y text-sm">
            {state.data.slice(0, 12).map((item) => (
              <li key={item.id} className="flex flex-wrap justify-between gap-x-4 gap-y-0.5 py-2.5">
                <span>
                  <span className="font-medium">{ACTION_LABEL[item.action] ?? item.action}</span>
                  {item.detail && <span className="text-muted">: {item.detail}</span>}
                </span>
                <time dateTime={item.created_at} className="text-muted text-xs tabular-nums">
                  {activityTime.format(new Date(item.created_at))}
                </time>
              </li>
            ))}
          </ol>
        ))}
    </Card>
  );
}
