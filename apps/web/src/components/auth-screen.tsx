"use client";

import { useEffect, useRef, useState } from "react";

import { ApiError } from "@/lib/api";
import { credentialsError, MIN_PASSWORD_LENGTH } from "@/lib/credentials";
import { clearIdleNotice, idleNoticePending } from "@/lib/privacy-prefs";
import { passkeyErrorMessage, passkeysSupported } from "@/lib/passkeys";

import { Wordmark } from "./brand";
import { PasswordInput } from "./password-input";
import { usePortfolio } from "./portfolio-provider";

type Mode = "signin" | "signup";

/** Entrar ou criar conta. Mostrada no lugar do app quando não há sessão. */
export function AuthScreen() {
  const { signIn, signUp, confirmTwoFactor, signInWithPasskey } = usePortfolio();
  const [canUsePasskey, setCanUsePasskey] = useState(false);
  const [mode, setMode] = useState<Mode>("signin");
  // Convite de quem administra o app: vem no `#convite=...` do link e nunca vai ao servidor
  // até o cadastro (o navegador não envia o que fica depois do `#`).
  const [invite, setInvite] = useState<string | null>(null);
  // Segunda etapa: a senha estava certa e falta o código do aplicativo autenticador.
  const [needsCode, setNeedsCode] = useState(false);
  const [code, setCode] = useState("");
  const [recovery, setRecovery] = useState(false);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // Só lê (sem apagar) ao montar: o modo estrito do React roda o inicializador duas vezes.
  const [idleNotice] = useState(idleNoticePending);
  useEffect(() => {
    clearIdleNotice(); // aparece uma vez: recarregar a página não repete
  }, []);
  // Ao voltar da etapa do código para a senha, o foco vai para o título (não cai no body).
  const passwordHeading = useRef<HTMLHeadingElement>(null);
  const cameBack = useRef(false);

  useEffect(() => {
    const found = new URLSearchParams(window.location.hash.slice(1)).get("convite");
    if (!found) return;
    // Fora do histórico e da barra de endereço assim que lido.
    window.history.replaceState(null, "", window.location.pathname + window.location.search);
    // Só lê o que veio no link, depois da primeira exibição.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setInvite(found);
    setMode("signup");
  }, []);

  useEffect(() => {
    if (!needsCode && cameBack.current) passwordHeading.current?.focus();
  }, [needsCode]);

  // Só depois de montar: o servidor não sabe se o navegador tem passkeys.
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setCanUsePasskey(passkeysSupported());
  }, []);

  function backToPassword() {
    cameBack.current = true;
    setNeedsCode(false);
    setRecovery(false);
    setCode("");
  }

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const invalid = credentialsError(email, password, mode);
    if (invalid) {
      setError(invalid);
      return;
    }
    setError(null);
    setBusy(true);
    try {
      if (mode === "signin") {
        if ((await signIn(email, password)) === "two_factor") setNeedsCode(true);
      } else {
        await signUp(email, password, invite ?? undefined);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não foi possível entrar.");
    } finally {
      setBusy(false);
    }
  }

  async function enterWithPasskey() {
    setError(null);
    setBusy(true);
    try {
      await signInWithPasskey();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : passkeyErrorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function submitCode(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!code.trim()) {
      setError("Digite o código.");
      return;
    }
    setError(null);
    setBusy(true);
    try {
      await confirmTwoFactor(code);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Código não aceito.");
      // Desafio vencido ou esgotado: só a senha abre um novo (identificador estável da API).
      if (err instanceof ApiError && err.code === "challenge_expired") backToPassword();
    } finally {
      setBusy(false);
    }
  }

  const signup = mode === "signup";
  return (
    <main className="bg-bg grid min-h-screen lg:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
      <aside
        aria-label="Sobre a Carteira"
        className="bg-panel text-on-panel relative hidden overflow-hidden p-12 lg:flex lg:flex-col lg:justify-between"
      >
        {/* O ipê da marca, grande e cortado pela borda: o único enfeite da tela. */}
        <span
          aria-hidden="true"
          className="bg-accent absolute -right-24 -bottom-24 size-80 rounded-full opacity-95"
        />
        <Wordmark />
        <div className="relative max-w-md">
          <p className="font-display text-5xl leading-[1.05] font-semibold text-balance">
            Tudo o que você investe, num lugar só.
          </p>
          <p className="text-on-panel-muted mt-5 text-lg">
            Ações, FIIs, ETFs e exterior com preço médio, proventos, metas por classe e plano de
            aporte, e o imposto de renda do mês e da declaração.
          </p>
        </div>
        <p className="text-on-panel-muted relative max-w-[22rem] text-sm">
          Seus dados ficam no servidor da sua família e não são vendidos nem compartilhados. Cada
          pessoa tem a própria conta, mas quem cuida do app guarda a chave de criptografia e,
          tecnicamente, consegue abrir os dados.
        </p>
      </aside>

      <div className="grid place-items-center px-4 py-10">
        <div className="w-full max-w-sm">
          <Wordmark className="mb-10 lg:hidden" />

          {needsCode ? (
            <>
              <h1 className="font-display text-3xl font-semibold">Código de verificação</h1>
              <p className="text-muted mt-1 text-sm">
                {recovery
                  ? "Digite um dos códigos de recuperação que você guardou. Cada um vale uma vez."
                  : "Abra o aplicativo autenticador e digite o código de 6 dígitos da Carteira."}
              </p>
              <form onSubmit={submitCode} className="mt-6 flex flex-col gap-4" noValidate>
                <label className="flex flex-col gap-1.5 text-sm font-medium">
                  {recovery ? "Código de recuperação" : "Código"}
                  <input
                    autoFocus
                    autoComplete="one-time-code"
                    inputMode={recovery ? "text" : "numeric"}
                    maxLength={recovery ? 11 : 7}
                    value={code}
                    onChange={(event) => setCode(event.target.value)}
                    className="border-line bg-surface focus-visible:outline-brand rounded-xl border px-3.5 py-3 text-base font-normal tracking-widest focus-visible:outline-2"
                  />
                </label>
                {error && (
                  <p role="alert" className="bg-surface text-loss rounded-xl p-3 text-sm">
                    {error}
                  </p>
                )}
                <button
                  type="submit"
                  disabled={busy}
                  className="bg-brand text-on-brand hover:bg-brand-strong focus-visible:outline-brand mt-2 rounded-full px-4 py-3 font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 disabled:opacity-60"
                >
                  {busy ? "Aguarde…" : "Confirmar"}
                </button>
              </form>
              <p className="text-muted mt-6 flex flex-col gap-2 text-sm">
                <button
                  type="button"
                  onClick={() => {
                    setRecovery(!recovery);
                    setCode("");
                    setError(null);
                  }}
                  className="text-brand self-start font-medium underline underline-offset-2"
                >
                  {recovery ? "Usar o código do aplicativo" : "Usar um código de recuperação"}
                </button>
                <button
                  type="button"
                  onClick={() => {
                    backToPassword();
                    setError(null);
                  }}
                  className="text-brand self-start font-medium underline underline-offset-2"
                >
                  Voltar para a senha
                </button>
              </p>
            </>
          ) : (
            <>
              <h1
                ref={passwordHeading}
                tabIndex={-1}
                className="font-display text-3xl font-semibold focus:outline-none"
              >
                {signup ? "Criar sua conta" : "Entrar na sua carteira"}
              </h1>
              {idleNotice && !signup && (
                <p role="status" className="bg-mist mt-3 rounded-xl p-3 text-sm">
                  Você saiu da conta por ficar um tempo sem usar o app. Entre de novo para
                  continuar.
                </p>
              )}
              <p className="text-muted mt-1 text-sm">
                {signup
                  ? "Seus dados ficam no servidor da sua família e não são vendidos nem compartilhados. Quem cuida do app guarda a chave de criptografia e, tecnicamente, consegue abrir os dados; outra pessoa da família só vê a sua carteira se você permitir."
                  : "Use o e-mail e a senha da sua conta."}
              </p>

              {signup && !invite && (
                <p className="bg-mist mt-4 rounded-xl p-3 text-sm">
                  Para criar a conta você pode precisar de um convite. Peça o link a quem instalou e
                  cuida do app. Sem ele, pode aparecer “Cadastro fechado”.
                </p>
              )}

              <form onSubmit={submit} className="mt-6 flex flex-col gap-4" noValidate>
                <label className="flex flex-col gap-1.5 text-sm font-medium">
                  E-mail
                  <input
                    type="email"
                    autoComplete="email"
                    required
                    value={email}
                    onChange={(event) => setEmail(event.target.value)}
                    className="border-line bg-surface focus-visible:outline-brand rounded-xl border px-3.5 py-3 text-base font-normal focus-visible:outline-2"
                  />
                </label>
                <label className="flex flex-col gap-1.5 text-sm font-medium">
                  Senha
                  <PasswordInput
                    autoComplete={signup ? "new-password" : "current-password"}
                    required
                    minLength={signup ? MIN_PASSWORD_LENGTH : undefined}
                    value={password}
                    onChange={(event) => setPassword(event.target.value)}
                    aria-describedby={signup ? "dica-senha" : undefined}
                    className="border-line bg-surface focus-visible:outline-brand rounded-xl border px-3.5 py-3 text-base font-normal focus-visible:outline-2"
                  />
                  {signup && (
                    <span id="dica-senha" className="text-muted text-xs font-normal">
                      Pelo menos {MIN_PASSWORD_LENGTH} caracteres. Uma frase com várias palavras é
                      mais segura e fácil de lembrar.
                    </span>
                  )}
                </label>

                {error && (
                  <p role="alert" className="bg-surface text-loss rounded-xl p-3 text-sm">
                    {error}
                  </p>
                )}

                <button
                  type="submit"
                  disabled={busy}
                  className="bg-brand text-on-brand hover:bg-brand-strong focus-visible:outline-brand mt-2 rounded-full px-4 py-3 font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 disabled:opacity-60"
                >
                  {busy ? "Aguarde…" : signup ? "Criar conta" : "Entrar"}
                </button>
              </form>

              {!signup && canUsePasskey && (
                <div className="mt-4 flex flex-col gap-2">
                  <p className="text-muted flex items-center gap-3 text-xs" aria-hidden="true">
                    <span className="bg-line h-px flex-1" />
                    ou
                    <span className="bg-line h-px flex-1" />
                  </p>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void enterWithPasskey()}
                    className="border-line bg-surface hover:bg-mist focus-visible:outline-brand rounded-full border px-4 py-3 font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 disabled:opacity-60"
                  >
                    Entrar com chave de acesso
                  </button>
                  <p className="text-muted text-xs">
                    Sem senha: o celular ou o computador confirma que é você (digital, rosto ou
                    PIN). Cadastre a chave de acesso em Conta, depois de entrar.
                  </p>
                </div>
              )}

              {!signup && (
                <details className="text-muted mt-6 text-sm">
                  <summary className="text-brand focus-visible:outline-brand cursor-pointer rounded-sm font-medium underline underline-offset-2 focus-visible:outline-2 focus-visible:outline-offset-2">
                    Esqueci a senha
                  </summary>
                  <p className="mt-2">
                    Peça um link para redefinir a senha a quem te convidou para o app (a pessoa que
                    instalou e cuida dele). O link vale por 30 minutos e uma vez só. Seus dados
                    continuam salvos.
                  </p>
                </details>
              )}

              {signup && invite && (
                <p className="text-muted mt-4 text-sm">
                  Você chegou por um convite: ele vale para uma conta só.
                </p>
              )}

              <p className="text-muted mt-6 text-sm">
                {signup ? "Já tem conta?" : "Primeiro acesso?"}{" "}
                <button
                  type="button"
                  onClick={() => {
                    setMode(signup ? "signin" : "signup");
                    setError(null);
                  }}
                  className="text-brand font-medium underline underline-offset-2"
                >
                  {signup ? "Entrar" : "Criar conta"}
                </button>
              </p>
            </>
          )}
        </div>
      </div>
    </main>
  );
}
