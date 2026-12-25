"use client";

import { TwoFactorCard } from "@/app/conta/two-factor-card";
import * as api from "@/lib/api";

import { Wordmark } from "./brand";
import { usePortfolio } from "./portfolio-provider";
import { BTN_SECONDARY } from "./ui";
import { useResource } from "./use-resource";

/**
 * Este servidor só abre os dados com a verificação em duas etapas: a pessoa a liga aqui, guarda
 * os códigos de recuperação e segue para a carteira. A API recusa todo o resto até lá.
 */
export function SecondStepGate() {
  const { retry, signOut } = usePortfolio();
  const { state, reload } = useResource(api.getTwoFactor);
  return (
    <main className="mx-auto flex min-h-screen w-full max-w-2xl flex-col gap-6 px-4 py-10">
      <Wordmark />
      <div>
        <h1 className="font-display text-3xl font-semibold">Falta um passo para entrar</h1>
        <p className="text-muted mt-2 text-sm">
          Esta carteira pode ser aberta pela internet. Por isso, além da senha, ela pede um código
          do seu celular. Você configura uma vez só, em cerca de 2 minutos.
        </p>
      </div>
      <TwoFactorCard state={state} reload={reload} onCodesSaved={() => void retry()} />
      <button
        type="button"
        className={`${BTN_SECONDARY} self-start`}
        onClick={() => void signOut()}
      >
        Sair
      </button>
    </main>
  );
}
