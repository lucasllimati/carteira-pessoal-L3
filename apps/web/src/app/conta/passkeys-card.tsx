"use client";

import { useEffect, useId, useRef, useState } from "react";

import { LoadError } from "@/components/load-error";
import { PasswordInput } from "@/components/password-input";
import { usePortfolio } from "@/components/portfolio-provider";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { createPasskey, passkeyErrorMessage, passkeysSupported } from "@/lib/passkeys";

const BUTTON =
  "border-line bg-surface hover:bg-mist focus-visible:outline-brand rounded-full border px-4 py-2 text-sm font-medium focus-visible:outline-2 focus-visible:outline-offset-2 disabled:cursor-not-allowed disabled:opacity-60";
const PRIMARY =
  "bg-brand text-on-brand hover:bg-brand-strong focus-visible:outline-brand rounded-full px-4 py-2 text-sm font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 disabled:opacity-60";
const INPUT =
  "border-line bg-bg focus-visible:outline-brand w-full rounded-xl border px-3.5 py-2.5 text-base focus-visible:outline-2 sm:text-sm";
const LINK =
  "text-brand focus-visible:outline-brand rounded-sm text-sm font-medium underline underline-offset-2 focus-visible:outline-2 focus-visible:outline-offset-2";

const when = new Intl.DateTimeFormat("pt-BR", { dateStyle: "short" });

type Step =
  | { kind: "idle" }
  | { kind: "add" }
  | { kind: "rename"; passkey: api.Passkey }
  | { kind: "remove"; passkey: api.Passkey };

/** "Usada em 05/12/2026" ou "Ainda não usada para entrar". */
export function lastUseText(passkey: api.Passkey): string {
  return passkey.last_used_at
    ? `Usada em ${when.format(new Date(passkey.last_used_at))}`
    : "Ainda não usada para entrar";
}

/**
 * Passkeys da conta: entrar sem senha com a digital, o rosto ou o PIN do aparelho.
 * Cadastrar e remover pedem a senha de novo (e o código, com o 2FA ligado); renomear, não.
 * Sem suporte no navegador (ou fora de https/localhost), a lista aparece mas o cadastro
 * explica o motivo.
 */
export function PasskeysCard({ askCode }: { askCode: boolean }) {
  const { retry } = usePortfolio();
  const { state, reload } = useResource(api.listPasskeys);
  const id = useId();
  const [supported, setSupported] = useState(false);
  const [step, setStep] = useState<Step>({ kind: "idle" });
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState("");
  const stepStart = useRef<HTMLDivElement>(null);
  const moved = useRef(false);

  useEffect(() => {
    // O servidor não sabe se o navegador tem passkeys: decide depois de montar.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setSupported(passkeysSupported());
  }, []);

  useEffect(() => {
    if (moved.current) stepStart.current?.focus();
  }, [step]);

  function go(next: Step, message = "") {
    moved.current = true;
    setNotice(message);
    setStep(next);
    setPassword("");
    setCode("");
    setName(
      next.kind === "rename" ? next.passkey.name : next.kind === "add" ? "Este aparelho" : "",
    );
    setError(null);
  }

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (err) {
      setError(err instanceof api.ApiError ? err.message : passkeyErrorMessage(err));
      if (err instanceof api.UnauthorizedError) await retry();
    } finally {
      setBusy(false);
    }
  }

  const needsReauth = step.kind === "add" || step.kind === "remove";
  const ready =
    (!needsReauth || (password && (!askCode || code))) && (step.kind === "remove" || name.trim());

  function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!ready || busy) return;
    const typedCode = askCode ? code : undefined;
    void run(async () => {
      if (step.kind === "add") {
        const { publicKey } = await api.passkeyRegistrationOptions(password, typedCode);
        const credential = await createPasskey(publicKey);
        await api.addPasskey(name, credential);
        go({ kind: "idle" }, "Passkey cadastrada. Na próxima vez, use “Entrar com passkey”.");
      } else if (step.kind === "rename") {
        await api.renamePasskey(step.passkey.id, name);
        go({ kind: "idle" }, "Nome trocado.");
      } else if (step.kind === "remove") {
        await api.removePasskey(step.passkey.id, password, typedCode);
        go({ kind: "idle" }, "Passkey removida. Ela não entra mais nesta conta.");
      }
      await reload();
    });
  }

  const passkeys = state.kind === "ready" ? state.data : [];
  return (
    <section
      aria-labelledby={`${id}-title`}
      className="bg-surface flex flex-col gap-3 rounded-2xl p-5 sm:p-6"
    >
      <h2 id={`${id}-title`} className="text-lg font-semibold">
        Passkeys
      </h2>
      <p className="text-muted text-sm">
        Entre sem digitar a senha: o celular ou o computador confirma que é você com a digital, o
        rosto ou o PIN. Vale como verificação forte, então o código do aplicativo não é pedido. A
        senha continua valendo; trocar ou redefinir a senha remove as passkeys (cadastre de novo).
      </p>
      <p role="status" className="text-gain text-sm empty:hidden">
        {notice}
      </p>
      <div ref={stepStart} tabIndex={-1} className="flex flex-col gap-3 focus:outline-none">
        {state.kind === "loading" && <div className="bg-mist h-16 animate-pulse rounded-xl" />}
        {state.kind === "error" && <LoadError message={state.message} onRetry={reload} />}
        {state.kind === "ready" && passkeys.length > 0 && (
          <ul className="divide-line flex flex-col divide-y">
            {passkeys.map((passkey) => (
              <li
                key={passkey.id}
                className="flex flex-col gap-1 py-2.5 sm:flex-row sm:items-center sm:gap-3"
              >
                <div className="min-w-0 flex-1">
                  <p className="truncate font-medium">{passkey.name}</p>
                  <p className="text-muted text-xs">
                    Cadastrada em {when.format(new Date(passkey.created_at))} ·{" "}
                    {lastUseText(passkey)}
                    {passkey.backed_up && " · Sincronizada na nuvem do aparelho"}
                  </p>
                </div>
                <div className="flex gap-3">
                  <button
                    type="button"
                    className={LINK}
                    onClick={() => go({ kind: "rename", passkey })}
                    aria-label={`Renomear a passkey ${passkey.name}`}
                  >
                    Renomear
                  </button>
                  <button
                    type="button"
                    className={`${LINK} text-loss`}
                    onClick={() => go({ kind: "remove", passkey })}
                    aria-label={`Remover a passkey ${passkey.name}`}
                  >
                    Remover
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}
        {state.kind === "ready" && passkeys.length === 0 && step.kind === "idle" && (
          <p className="bg-mist rounded-xl p-3 text-sm">
            Nenhuma passkey ainda. Cadastre uma em cada aparelho que você usa para entrar.
          </p>
        )}
        {state.kind === "ready" && step.kind === "idle" && (
          <div className="flex flex-col gap-2">
            <button
              type="button"
              className={`${PRIMARY} self-start`}
              disabled={!supported}
              onClick={() => go({ kind: "add" })}
            >
              Cadastrar passkey neste aparelho
            </button>
            {!supported && (
              <p className="text-muted text-xs">
                Este navegador não oferece passkeys aqui. Elas funcionam em https ou no próprio
                computador (localhost), em navegadores atuais.
              </p>
            )}
          </div>
        )}
        {state.kind === "ready" && step.kind !== "idle" && (
          <form className="flex flex-col gap-3 sm:max-w-sm" onSubmit={submit}>
            <p className="text-muted text-sm">
              {step.kind === "add" &&
                "Confirme a senha. Depois o aparelho pede a digital, o rosto ou o PIN."}
              {step.kind === "rename" && "Um nome que diga qual é o aparelho."}
              {step.kind === "remove" &&
                `“${step.passkey.name}” deixa de entrar nesta conta. Confirme a senha.`}
            </p>
            {step.kind !== "remove" && (
              <>
                <label htmlFor={`${id}-name`} className="text-sm font-medium">
                  Nome da passkey
                </label>
                <input
                  id={`${id}-name`}
                  maxLength={60}
                  value={name}
                  onChange={(event) => setName(event.target.value)}
                  className={INPUT}
                />
              </>
            )}
            {needsReauth && (
              <>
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
              </>
            )}
            {needsReauth && askCode && (
              <>
                <label htmlFor={`${id}-code`} className="text-sm font-medium">
                  Código do aplicativo (ou de recuperação)
                </label>
                <input
                  id={`${id}-code`}
                  autoComplete="one-time-code"
                  value={code}
                  onChange={(event) => setCode(event.target.value)}
                  className={`${INPUT} sm:max-w-48`}
                />
              </>
            )}
            {error && (
              <p role="alert" className="text-loss text-sm">
                {error}
              </p>
            )}
            <div className="flex flex-wrap gap-2">
              <button type="submit" className={PRIMARY} disabled={!ready || busy}>
                {busy
                  ? "Aguarde…"
                  : step.kind === "add"
                    ? "Continuar no aparelho"
                    : step.kind === "rename"
                      ? "Salvar nome"
                      : "Remover passkey"}
              </button>
              <button type="button" className={BUTTON} onClick={() => go({ kind: "idle" })}>
                Cancelar
              </button>
            </div>
          </form>
        )}
      </div>
    </section>
  );
}
