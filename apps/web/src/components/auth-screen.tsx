"use client";

import { useState } from "react";

import { credentialsError, MIN_PASSWORD_LENGTH } from "@/lib/credentials";

import { Wordmark } from "./brand";
import { PasswordInput } from "./password-input";
import { usePortfolio } from "./portfolio-provider";

type Mode = "signin" | "signup";

/** Entrar ou criar conta. Mostrada no lugar do app quando não há sessão. */
export function AuthScreen() {
  const { signIn, signUp } = usePortfolio();
  const [mode, setMode] = useState<Mode>("signin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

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
      await (mode === "signin" ? signIn : signUp)(email, password);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não foi possível entrar.");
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
          Roda no seu computador. Cada pessoa da família tem a própria conta.
        </p>
      </aside>

      <div className="grid place-items-center px-4 py-10">
        <div className="w-full max-w-sm">
          <Wordmark className="mb-10 lg:hidden" />

          <h1 className="font-display text-3xl font-semibold">
            {signup ? "Criar sua conta" : "Entrar na sua carteira"}
          </h1>
          <p className="text-muted mt-1 text-sm">
            {signup
              ? "Seus investimentos ficam salvos no seu computador, separados por conta."
              : "Use o e-mail e a senha da sua conta."}
          </p>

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
                  Pelo menos {MIN_PASSWORD_LENGTH} caracteres. Uma frase com várias palavras é mais
                  segura e fácil de lembrar.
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
        </div>
      </div>
    </main>
  );
}
