"use client";

import { useState } from "react";

import { credentialsError, MIN_PASSWORD_LENGTH } from "@/lib/credentials";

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
    <main className="bg-bg grid min-h-screen place-items-center px-4 py-10">
      <div className="w-full max-w-sm">
        <div className="mb-8 flex items-center gap-2">
          <span
            aria-hidden="true"
            className="bg-petrol text-on-petrol grid size-9 place-items-center rounded-lg font-bold"
          >
            C
          </span>
          <span className="text-xl font-semibold tracking-tight">Carteira</span>
        </div>

        <h1 className="text-2xl font-semibold tracking-tight">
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
              className="border-line bg-surface focus-visible:outline-petrol rounded-lg border px-3 py-2.5 text-base font-normal focus-visible:outline-2"
            />
          </label>
          <label className="flex flex-col gap-1.5 text-sm font-medium">
            Senha
            <input
              type="password"
              autoComplete={signup ? "new-password" : "current-password"}
              required
              minLength={signup ? MIN_PASSWORD_LENGTH : undefined}
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              aria-describedby={signup ? "dica-senha" : undefined}
              className="border-line bg-surface focus-visible:outline-petrol rounded-lg border px-3 py-2.5 text-base font-normal focus-visible:outline-2"
            />
            {signup && (
              <span id="dica-senha" className="text-muted text-xs font-normal">
                Pelo menos {MIN_PASSWORD_LENGTH} caracteres. Uma frase com várias palavras é mais
                segura e fácil de lembrar.
              </span>
            )}
          </label>

          {error && (
            <p role="alert" className="bg-surface text-loss rounded-lg p-3 text-sm">
              {error}
            </p>
          )}

          <button
            type="submit"
            disabled={busy}
            className="bg-petrol text-on-petrol hover:bg-petrol-strong focus-visible:outline-petrol rounded-lg px-4 py-2.5 font-medium focus-visible:outline-2 focus-visible:outline-offset-2 disabled:opacity-60"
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
            className="text-petrol font-medium underline underline-offset-2"
          >
            {signup ? "Entrar" : "Criar conta"}
          </button>
        </p>
      </div>
    </main>
  );
}
