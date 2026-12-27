"use client";

import { useEffect, useId, useRef, useState } from "react";

import { CopyButton } from "@/components/copy-button";
import { LoadError } from "@/components/load-error";
import { PasswordInput } from "@/components/password-input";
import { usePortfolio } from "@/components/portfolio-provider";
import type { Resource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { BTN_PRIMARY, BTN_SECONDARY, CARD } from "@/components/ui";
import { Pulse } from "@/components/card";

const INPUT =
  "border-line bg-bg focus-visible:outline-brand w-full rounded-xl border px-3.5 py-2.5 text-base focus-visible:outline-2 sm:text-sm";

type Step =
  | { kind: "idle" }
  | { kind: "setup"; data: api.TwoFactorSetup }
  | { kind: "codes"; codes: string[] }
  | { kind: "manage"; action: "disable" | "regenerate" };

function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : "Erro inesperado.";
}

/** "1 código de recuperação ainda não usado" / "3 códigos ... não usados". */
export function recoveryLeftText(count: number): string {
  return count === 1
    ? "1 código de recuperação ainda não usado."
    : `${count} códigos de recuperação ainda não usados.`;
}

/**
 * Verificação em duas etapas: liga com o aplicativo autenticador (QR ou chave digitada),
 * mostra os códigos de recuperação uma vez, desliga ou gera novos códigos (senha + código).
 * O estado (ligada ou não) vem da tela da conta, que também o usa para pedir o código ao
 * sair dos outros dispositivos ou apagar a conta.
 *
 * A cada troca de etapa o foco vai para o começo da etapa nova (o botão clicado some), e o
 * resultado de cada ação é anunciado numa região de status.
 */
export function TwoFactorCard({
  state,
  reload,
  onCodesSaved,
}: {
  state: Resource<api.TwoFactorStatus>;
  reload: () => Promise<void>;
  /** Na tela que exige a verificação: só segue depois de a pessoa guardar os códigos. */
  onCodesSaved?: () => void;
}) {
  const { retry } = usePortfolio();
  const id = useId();
  const [step, setStep] = useState<Step>({ kind: "idle" });
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState("");
  const stepStart = useRef<HTMLDivElement>(null);
  const moved = useRef(false);

  useEffect(() => {
    if (moved.current) stepStart.current?.focus();
  }, [step]);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (err) {
      setError(messageOf(err));
      if (err instanceof api.UnauthorizedError) await retry();
    } finally {
      setBusy(false);
    }
  }

  function reset(next: Step = { kind: "idle" }, message = "") {
    moved.current = true;
    setNotice(message);
    setStep(next);
    setPassword("");
    setCode("");
    setError(null);
  }

  const errorBox = error && (
    <p role="alert" className="text-loss text-sm">
      {error}
    </p>
  );

  return (
    <section aria-labelledby={`${id}-title`} className={CARD}>
      <h2 id={`${id}-title`} className="font-display text-lg font-semibold">
        Verificação em duas etapas
      </h2>
      <p role="status" className="text-gain text-sm empty:hidden">
        {notice}
      </p>
      <div ref={stepStart} tabIndex={-1} className="flex flex-col gap-3 focus:outline-none">
        {state.kind === "loading" && (
          <Pulse
            label="Carregando a verificação em duas etapas…"
            className="bg-mist h-60 rounded-xl sm:h-48"
          />
        )}
        {state.kind === "error" && <LoadError message={state.message} onRetry={reload} />}
        {state.kind === "ready" && step.kind === "codes" && (
          <div className="flex flex-col gap-3">
            <p className="bg-warn-bg text-warn-ink rounded-xl p-3 text-sm">
              Guarde estes códigos num lugar seguro, fora do computador (papel ou gerenciador de
              senhas). Cada um entra uma vez, se você perder o celular. Eles não aparecem de novo.
            </p>
            <ol className="grid grid-cols-2 gap-2 font-mono text-sm sm:grid-cols-5">
              {step.codes.map((item) => (
                <li key={item} className="bg-mist rounded-lg px-2 py-1 text-center">
                  {item}
                </li>
              ))}
            </ol>
            <div className="flex flex-wrap gap-2">
              <CopyButton text={step.codes.join("\n")} label="Copiar os códigos de recuperação" />
              <button
                type="button"
                className={BTN_SECONDARY}
                onClick={() => {
                  reset({ kind: "idle" }, "Códigos guardados.");
                  onCodesSaved?.();
                }}
              >
                Já guardei
              </button>
            </div>
          </div>
        )}
        {state.kind === "ready" && step.kind !== "codes" && !state.data.enabled && (
          <>
            <p className="text-muted text-sm">
              Além da senha, o login pede um código de 6 dígitos do aplicativo autenticador do
              celular (Google Authenticator, Microsoft Authenticator, 1Password e outros).
              Recomendado antes de abrir a carteira para a família ou pela internet.
            </p>
            {step.kind === "idle" && (
              <form
                className="flex flex-col gap-3 sm:max-w-sm"
                onSubmit={(event) => {
                  event.preventDefault();
                  if (!password || busy) return;
                  void run(async () => {
                    const data = await api.setupTwoFactor(password);
                    reset({ kind: "setup", data }, "Leia o QR no aplicativo autenticador.");
                  });
                }}
              >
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
                {errorBox}
                <button
                  type="submit"
                  className={`${BTN_PRIMARY} self-start`}
                  disabled={!password || busy}
                >
                  {busy ? "Preparando…" : "Ligar a verificação em duas etapas"}
                </button>
              </form>
            )}
            {step.kind === "setup" && (
              <form
                className="flex flex-col gap-3"
                onSubmit={(event) => {
                  event.preventDefault();
                  if (!code || busy) return;
                  void run(async () => {
                    const { recovery_codes: codes } = await api.enableTwoFactor(code);
                    reset({ kind: "codes", codes }, "Verificação em duas etapas ligada.");
                    await reload();
                    // A moldura relê a conta (faixa "Proteja sua conta"); com `onCodesSaved`
                    // isso tiraria os códigos da tela antes da hora.
                    if (!onCodesSaved) void retry();
                  });
                }}
              >
                <ol className="text-muted flex list-decimal flex-col gap-1 pl-5 text-sm">
                  <li>No aplicativo autenticador, toque em adicionar e leia o QR.</li>
                  <li>Sem câmera? Digite a chave abaixo no aplicativo.</li>
                  <li>Digite o código de 6 dígitos que aparecer.</li>
                </ol>
                {/* eslint-disable-next-line @next/next/no-img-element -- SVG em data URI, sem otimização */}
                <img
                  src={step.data.qr_data_uri}
                  alt="QR para o aplicativo autenticador"
                  width={200}
                  height={200}
                  className="rounded-xl bg-white p-2"
                />
                <p className="flex flex-wrap items-center gap-2 text-sm">
                  <span className="text-muted">Chave:</span>
                  <code className="bg-mist rounded px-2 py-1 font-mono break-all">
                    {step.data.secret}
                  </code>
                  <CopyButton text={step.data.secret} label="Copiar a chave do autenticador" />
                </p>
                <label htmlFor={`${id}-code`} className="text-sm font-medium">
                  Código do aplicativo
                </label>
                <input
                  id={`${id}-code`}
                  autoComplete="one-time-code"
                  inputMode="numeric"
                  maxLength={7}
                  value={code}
                  onChange={(event) => setCode(event.target.value)}
                  className={`${INPUT} sm:max-w-40`}
                />
                {errorBox}
                <div className="flex flex-wrap gap-2">
                  <button type="submit" className={BTN_PRIMARY} disabled={!code || busy}>
                    {busy ? "Conferindo…" : "Confirmar e ligar"}
                  </button>
                  <button type="button" className={BTN_SECONDARY} onClick={() => reset()}>
                    Cancelar
                  </button>
                </div>
              </form>
            )}
          </>
        )}
        {state.kind === "ready" && step.kind !== "codes" && state.data.enabled && (
          <>
            <p className="text-sm">
              <span className="text-gain font-semibold">Ligada.</span>{" "}
              <span className="text-muted">{recoveryLeftText(state.data.recovery_codes_left)}</span>
            </p>
            {step.kind !== "manage" ? (
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  className={BTN_SECONDARY}
                  onClick={() => reset({ kind: "manage", action: "regenerate" })}
                >
                  Gerar novos códigos de recuperação
                </button>
                <button
                  type="button"
                  className={BTN_SECONDARY}
                  onClick={() => reset({ kind: "manage", action: "disable" })}
                >
                  Desligar
                </button>
              </div>
            ) : (
              <form
                className="flex flex-col gap-3 sm:max-w-sm"
                onSubmit={(event) => {
                  event.preventDefault();
                  if (!password || !code || busy) return;
                  void run(async () => {
                    if (step.action === "disable") {
                      await api.disableTwoFactor(password, code);
                      reset({ kind: "idle" }, "Verificação em duas etapas desligada.");
                    } else {
                      const { recovery_codes: codes } = await api.newRecoveryCodes(password, code);
                      reset({ kind: "codes", codes }, "Novos códigos de recuperação gerados.");
                    }
                    await reload();
                    void retry(); // a moldura relê a conta (faixa "Proteja sua conta")
                  });
                }}
              >
                <p className="text-muted text-sm">
                  {step.action === "disable"
                    ? "Para desligar, confirme a senha e um código do aplicativo (ou de recuperação)."
                    : "Os códigos antigos deixam de valer. Confirme a senha e um código do aplicativo."}
                </p>
                <label htmlFor={`${id}-manage-password`} className="text-sm font-medium">
                  Senha atual
                </label>
                <PasswordInput
                  id={`${id}-manage-password`}
                  autoComplete="current-password"
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  className={INPUT}
                />
                <label htmlFor={`${id}-manage-code`} className="text-sm font-medium">
                  Código
                </label>
                <input
                  id={`${id}-manage-code`}
                  autoComplete="one-time-code"
                  value={code}
                  onChange={(event) => setCode(event.target.value)}
                  className={`${INPUT} sm:max-w-48`}
                />
                {errorBox}
                <div className="flex flex-wrap gap-2">
                  <button
                    type="submit"
                    className={BTN_PRIMARY}
                    disabled={!password || !code || busy}
                  >
                    {busy
                      ? "Conferindo…"
                      : step.action === "disable"
                        ? "Desligar"
                        : "Gerar novos códigos"}
                  </button>
                  <button type="button" className={BTN_SECONDARY} onClick={() => reset()}>
                    Cancelar
                  </button>
                </div>
              </form>
            )}
          </>
        )}
      </div>
    </section>
  );
}
