"use client";

import Link from "next/link";
import { useEffect, useId, useState } from "react";

import { Wordmark } from "@/components/brand";
import { PasswordInput } from "@/components/password-input";
import * as api from "@/lib/api";
import { MIN_PASSWORD_LENGTH, newPasswordError } from "@/lib/credentials";

type Step =
  | { kind: "reading" }
  | { kind: "no_link" }
  | { kind: "form"; token: string }
  | { kind: "invalid"; message: string }
  | { kind: "done" };

const INVALID_LINK = "reset_link_invalid";

const INPUT =
  "border-line bg-surface focus-visible:outline-brand rounded-xl border px-3.5 py-3 text-base font-normal focus-visible:outline-2";
const PRIMARY =
  "bg-brand text-on-brand hover:bg-brand-strong focus-visible:outline-brand rounded-full px-5 py-3 font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 disabled:opacity-60";

/**
 * Senha nova com o link gerado por quem administra o app (`/redefinir-senha#token`).
 * O token vem depois do `#` (o navegador não o envia ao servidor) e sai da barra de
 * endereço e do histórico assim que é lido.
 */
export function ResetView() {
  const id = useId();
  const [step, setStep] = useState<Step>({ kind: "reading" });
  const [next, setNext] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const read = (first: boolean) => {
      const token = window.location.hash.slice(1);
      if (token) window.history.replaceState(null, "", window.location.pathname);
      // Link colado na mesma aba só muda o `#` (sem recarregar): um token novo reabre o formulário.
      if (token || first) setStep(token ? { kind: "form", token } : { kind: "no_link" });
      if (token) setError(null);
    };
    read(true);
    const onHash = () => read(false);
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (step.kind !== "form" || busy) return;
    const problem = newPasswordError(next, confirmation);
    if (problem) {
      setError(problem);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api.resetPassword(step.token, next);
      setStep({ kind: "done" });
    } catch (failure) {
      // Link inválido, usado ou vencido: tentar de novo não adianta (o token já saiu da URL).
      if (failure instanceof api.ApiError && failure.code === INVALID_LINK) {
        setStep({ kind: "invalid", message: failure.message });
        return;
      }
      setError(failure instanceof Error ? failure.message : "Não foi possível redefinir a senha.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="grid min-h-screen place-items-center px-4 py-10">
      <div className="w-full max-w-sm">
        <Wordmark className="mb-10" />
        <h1 className="font-display text-3xl font-semibold">Redefinir senha</h1>

        {step.kind === "reading" && <p className="text-muted mt-2 text-sm">Abrindo o link…</p>}

        {step.kind === "no_link" && (
          <p className="text-muted mt-2 text-sm">
            Este endereço precisa do link completo que você recebeu. Se não tem um, peça a quem
            administra o app: o link vale por 30 minutos e uma vez só.
          </p>
        )}

        {step.kind === "invalid" && (
          <p role="alert" className="bg-surface text-loss mt-4 rounded-xl p-3 text-sm">
            {step.message}
          </p>
        )}

        {step.kind === "done" && (
          <div className="mt-2 flex flex-col gap-4" role="status">
            <p className="text-sm">
              Senha redefinida. Por segurança, todos os aparelhos foram desconectados: entre de novo
              com a senha nova.
            </p>
            <Link href="/" className={`${PRIMARY} self-start`}>
              Entrar
            </Link>
          </div>
        )}

        {step.kind === "form" && (
          <form onSubmit={submit} className="mt-6 flex flex-col gap-3" noValidate>
            <p className="text-muted text-sm">Escolha a senha nova da sua conta.</p>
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
              Pelo menos {MIN_PASSWORD_LENGTH} caracteres. Uma frase com várias palavras é mais
              segura e fácil de lembrar.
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
            {error && (
              <p role="alert" className="bg-surface text-loss rounded-xl p-3 text-sm">
                {error}
              </p>
            )}
            <button type="submit" disabled={busy} className={`${PRIMARY} mt-2`}>
              {busy ? "Salvando…" : "Salvar senha nova"}
            </button>
          </form>
        )}
      </div>
    </main>
  );
}
