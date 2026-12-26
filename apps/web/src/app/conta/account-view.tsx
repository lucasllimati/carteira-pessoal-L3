"use client";

import { useSearchParams } from "next/navigation";
import { useId, useRef, useState } from "react";

import { usePortfolio } from "@/components/portfolio-provider";
import { LoadError } from "@/components/load-error";
import { PasswordInput } from "@/components/password-input";
import { ShowMore } from "@/components/show-more";
import { useResource } from "@/components/use-resource";
import { DELETE_CONFIRMATION, deleteConfirmationReady } from "@/lib/account";
import { activityDetail, activityLabel } from "@/lib/activity-labels";
import * as api from "@/lib/api";
import { deviceName, lastUse, revokedMessage, signedInAt } from "@/lib/devices";
import { saveFile } from "@/lib/save-file";
import { moveTab } from "@/lib/tabs";
import { MIN_PASSWORD_LENGTH, newPasswordError } from "@/lib/credentials";

import { StartScreenPicker } from "@/components/start-screen";
import { ThemePicker } from "@/components/theme-picker";

import { InstallCard } from "./install-card";
import { PhoneNoticesCard } from "./phone-notices-card";
import { PrivacyCard } from "./privacy-card";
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

/** Quem está com a conta aberta: desconecta um aparelho da lista ou todos os outros. */
function SessionsCard({ askCode }: { askCode: boolean }) {
  const { state, reload } = useResource(api.getSessions);
  const [shown, setShown] = useState(FIRST_SHOWN);
  const { outcome, run } = useAction();
  const id = useId();
  // null = todos os outros; senão, só o aparelho escolhido na lista.
  const [target, setTarget] = useState<api.DeviceSession | null>(null);
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const passwordField = useRef<HTMLInputElement>(null);
  const busy = outcome.kind === "busy";
  const ready = password.length > 0 && (!askCode || code.trim().length > 0);

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (!ready || busy) return;
    void run(async () => {
      const given = askCode ? code : undefined;
      let message: string;
      if (target === null) {
        message = revokedMessage(await api.revokeOtherSessions(password, given));
      } else {
        await api.revokeSession(target.id, password, given);
        message = `${deviceName(target)}: desconectado.`;
      }
      setPassword("");
      setCode("");
      setTarget(null);
      await reload();
      return message;
    });
  };

  return (
    <Card>
      <h2 className="font-display text-lg font-semibold">Aparelhos conectados</h2>
      <p className="text-muted text-sm">
        Navegadores e celulares com a sua conta aberta. Não reconhece um deles? Desconecte e troque
        a senha. Um aparelho sai sozinho depois de 14 dias sem uso.
      </p>
      {state.kind === "loading" && (
        <Pulse label="Carregando os aparelhos…" className="bg-mist h-24 rounded-xl" />
      )}
      {state.kind === "error" && <LoadError message={state.message} onRetry={reload} />}
      {state.kind === "ready" && (
        <ul className="divide-line flex flex-col divide-y" aria-label="Aparelhos conectados">
          {state.data.slice(0, shown).map((session) => (
            <li key={session.id} className="flex items-center justify-between gap-3 py-3">
              <div className="min-w-0">
                <p className="text-sm font-medium">
                  {deviceName(session)}
                  {session.current && <span className="text-muted"> (este aparelho)</span>}
                </p>
                <p className="text-muted text-xs">
                  {lastUse(session)}, {signedInAt(session)}
                </p>
              </div>
              {!session.current && (
                <button
                  type="button"
                  aria-label={`Desconectar ${deviceName(session)}, ${signedInAt(session)}`}
                  onClick={() => {
                    setTarget(session);
                    passwordField.current?.focus();
                  }}
                  className={`${BTN_SECONDARY} shrink-0`}
                >
                  Desconectar
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
      {state.kind === "ready" && state.data.length > shown && (
        <ShowMore
          remaining={state.data.length - shown}
          onClick={() => setShown(state.data.length)}
        />
      )}
      <form onSubmit={submit} className="flex flex-col gap-3 sm:max-w-sm">
        <p id={`${id}-target`} className="text-sm">
          {target === null
            ? "Para desconectar todos os outros de uma vez, confirme que é você."
            : `Para desconectar ${deviceName(target)}, confirme que é você.`}
        </p>
        <label htmlFor={`${id}-password`} className="text-sm font-medium">
          Senha atual
        </label>
        <PasswordInput
          ref={passwordField}
          id={`${id}-password`}
          aria-describedby={`${id}-target`}
          autoComplete="current-password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          className={INPUT}
        />
        {askCode && <CodeField id={`${id}-code`} value={code} onChange={setCode} />}
        <div className="flex flex-wrap gap-2">
          <button type="submit" className={BTN_SECONDARY} disabled={!ready || busy}>
            {busy
              ? "Desconectando…"
              : target === null
                ? "Sair dos outros dispositivos"
                : "Desconectar o aparelho escolhido"}
          </button>
          {target !== null && (
            <button type="button" className={BTN_SECONDARY} onClick={() => setTarget(null)}>
              Cancelar
            </button>
          )}
        </div>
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
  const asked = useSearchParams().get("aba");
  const [tab, setTab] = useState<AccountTab>(
    () => TABS.find((option) => option.value === asked)?.value ?? "seguranca",
  );
  const show = (next: AccountTab) => {
    setTab(next);
    // Recarregar ou guardar o endereço volta para a mesma aba.
    window.history.replaceState(null, "", `/conta?aba=${next}`);
  };
  // Com o 2FA ligado, sair dos outros dispositivos e apagar a conta pedem também o código.
  const askCode = twoFactor.state.kind === "ready" && twoFactor.state.data.enabled;
  return (
    <div className="flex max-w-2xl flex-col gap-5 xl:max-w-none">
      <div className="flex flex-col gap-1">
        <h1 className="sr-only">Conta e privacidade</h1>
        {session.kind === "signed-in" && (
          <p className="text-muted">Conectado como {session.account.email}</p>
        )}
        <p className="text-muted max-w-2xl text-sm">
          Seus dados ficam no servidor da sua família e não são vendidos nem compartilhados. Quem
          cuida do app guarda a chave de criptografia e, tecnicamente, consegue abrir os dados;
          outra pessoa da família só vê a sua carteira se você permitir.
        </p>
      </div>
      <div
        role="tablist"
        aria-label="Parte da conta"
        className="bg-mist flex w-fit max-w-full overflow-x-auto rounded-full p-1 text-sm font-medium"
      >
        {TABS.map((option) => (
          <button
            key={option.value}
            type="button"
            role="tab"
            id={`conta-aba-${option.value}`}
            aria-controls={`conta-${option.value}`}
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
              show(next);
              document.getElementById(`conta-aba-${next}`)?.focus();
            }}
            onClick={() => show(option.value)}
            className={`focus-visible:outline-brand shrink-0 rounded-full px-4 py-1.5 focus-visible:outline-2 focus-visible:outline-offset-2 ${
              tab === option.value ? "bg-accent text-on-accent" : "text-muted hover:text-ink"
            }`}
          >
            {option.label}
          </button>
        ))}
      </div>
      {/* As três ficam montadas: trocar de aba não apaga o que foi digitado. */}
      <Panel value="seguranca" tab={tab}>
        <TwoFactorCard state={twoFactor.state} reload={twoFactor.reload} />
        <PasskeysCard askCode={askCode} />
        <PasswordCard askCode={askCode} />
        <SessionsCard askCode={askCode} />
        <ActivityCard />
      </Panel>
      <Panel value="aparelho" tab={tab}>
        <ThemePicker />
        <StartScreenPicker />
        <PrivacyCard />
        <PhoneNoticesCard />
        <InstallCard />
      </Panel>
      <Panel value="dados" tab={tab}>
        <ExportCard askCode={askCode} />
        <DeleteCard askCode={askCode} />
      </Panel>
    </div>
  );
}

type AccountTab = "seguranca" | "aparelho" | "dados";
/** Segurança primeiro: é o que protege a conta, e para onde os avisos do app apontam. */
const TABS: { value: AccountTab; label: string }[] = [
  { value: "seguranca", label: "Segurança" },
  { value: "aparelho", label: "Este aparelho" },
  { value: "dados", label: "Meus dados" },
];

/** No computador largo, duas colunas: uma só deixava metade da tela vazia. */
function Panel({
  value,
  tab,
  children,
}: {
  value: AccountTab;
  tab: AccountTab;
  children: React.ReactNode;
}) {
  return (
    <div
      role="tabpanel"
      id={`conta-${value}`}
      aria-labelledby={`conta-aba-${value}`}
      hidden={tab !== value}
      className={
        tab === value
          ? "flex flex-col gap-5 xl:block xl:columns-2 xl:gap-6 xl:[&>*]:mb-6 xl:[&>*]:break-inside-avoid"
          : "hidden"
      }
    >
      {children}
    </div>
  );
}

/** Listas longas de Conta começam curtas; "Mostrar mais" traz o resto. */
const FIRST_SHOWN = 5;

const activityTime = new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeStyle: "short" });

/** O que mudou na conta (auditoria): útil quando a família divide o computador. */
function ActivityCard() {
  const { state, reload } = useResource(api.getActivity);
  const [shown, setShown] = useState(FIRST_SHOWN);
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
            {state.data.slice(0, shown).map((item) => (
              <li key={item.id} className="flex flex-wrap justify-between gap-x-4 gap-y-0.5 py-2.5">
                <span>
                  <span className="font-medium">{activityLabel(item.action)}</span>
                  {item.detail && (
                    <span className="text-muted">: {activityDetail(item.detail, item.action)}</span>
                  )}
                </span>
                <time dateTime={item.created_at} className="text-muted text-xs tabular-nums">
                  {activityTime.format(new Date(item.created_at))}
                </time>
              </li>
            ))}
          </ol>
        ))}
      {state.kind === "ready" && state.data.length > shown && (
        <ShowMore
          remaining={state.data.length - shown}
          onClick={() => setShown(state.data.length)}
        />
      )}
    </Card>
  );
}
