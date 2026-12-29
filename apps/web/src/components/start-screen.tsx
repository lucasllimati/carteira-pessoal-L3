"use client";

import { usePathname, useRouter } from "next/navigation";
import { useEffect, useId, useState } from "react";

import {
  markOpened,
  openingTarget,
  saveStartScreen,
  START_SCREENS,
  startScreen,
  type StartScreen,
} from "@/lib/start-screen";

import {
  setEssentialOnly,
  setOnlySpending,
  useEssentialOnly,
  useOnlySpending,
} from "@/lib/menu-mode";

import { usePortfolio } from "./portfolio-provider";
import { CARD, CARD_TITLE, SUBTITLE } from "./ui";

/**
 * Na abertura do app, leva à tela que a pessoa escolheu, sem montar (nem buscar os dados
 * da) Visão geral antes. Um link direto para outra tela é respeitado.
 */
export function OpenAtStartScreen({
  email,
  children,
}: {
  email: string;
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const [target, setTarget] = useState(() => openingTarget(email, pathname));
  // Chegou: daqui em diante a Visão geral abre normalmente.
  if (target !== null && pathname !== "/") setTarget(null);

  useEffect(() => {
    markOpened();
    if (target !== null) router.replace(target);
  }, [router, target]);

  if (target !== null && pathname === "/") {
    const label = START_SCREENS.find((screen) => screen.href === target)?.label;
    return (
      <p role="status" className="text-muted text-sm">
        Abrindo {label}…
      </p>
    );
  }
  return <>{children}</>;
}

/** Cartão "Tela inicial" (Conta e primeira entrada): rádios nativos, troca na hora. */
export function StartScreenPicker() {
  const { session } = usePortfolio();
  if (session.kind !== "signed-in") return null;
  return <Picker key={session.account.email} email={session.account.email} />;
}

function Picker({ email }: { email: string }) {
  const [chosen, setChosen] = useState<StartScreen>(() => startScreen(email));
  const spending = useOnlySpending(email);
  const essential = useEssentialOnly(email);
  const id = useId();
  return (
    <section aria-labelledby={`${id}-title`} className={CARD}>
      <div>
        <h2 id={`${id}-title`} className={CARD_TITLE}>
          Tela inicial
        </h2>
        <p id={`${id}-hint`} className={SUBTITLE}>
          Onde o app abre quando você entra. Fica lembrada neste navegador, e dá para trocar em
          Conta.
        </p>
      </div>
      <fieldset
        aria-labelledby={`${id}-title`}
        aria-describedby={`${id}-hint`}
        className="m-0 grid min-w-0 gap-3 border-0 p-0 sm:grid-cols-2"
      >
        {START_SCREENS.map((screen) => (
          <label
            key={screen.href}
            className="border-line hover:border-muted has-checked:border-brand has-checked:ring-brand has-focus-visible:outline-brand flex min-h-11 cursor-pointer items-center gap-3 rounded-xl border px-4 py-3 has-checked:ring-1 has-focus-visible:outline-2 has-focus-visible:outline-offset-2"
          >
            <input
              type="radio"
              name={id}
              value={screen.href}
              checked={screen.href === chosen}
              onChange={() => {
                saveStartScreen(email, screen.href);
                setChosen(screen.href);
              }}
              className="accent-brand size-4 shrink-0"
            />
            <span>
              <span className="block text-sm font-medium">{screen.label}</span>
              <span className="text-muted block text-xs">{screen.hint}</span>
            </span>
          </label>
        ))}
      </fieldset>
      <label className="flex min-h-11 cursor-pointer items-start gap-3 text-sm">
        <input
          type="checkbox"
          checked={spending}
          onChange={(event) => {
            setOnlySpending(email, event.target.checked);
            setChosen(startScreen(email));
          }}
          className="accent-brand mt-0.5 size-4 shrink-0"
        />
        <span>
          <span className="block font-medium">Só quero cuidar dos gastos</span>
          <span className="text-muted block text-xs">
            O menu fica só com o dia a dia e o app abre em Finanças. Nada é apagado, e &quot;Ir
            para…&quot; continua achando os investimentos.
          </span>
        </span>
      </label>
      <label className="flex min-h-11 cursor-pointer items-start gap-3 text-sm">
        <input
          type="checkbox"
          checked={essential}
          onChange={(event) => setEssentialOnly(email, event.target.checked)}
          className="accent-brand mt-0.5 size-4 shrink-0"
        />
        <span>
          <span className="block font-medium">Mostrar só o essencial</span>
          <span className="text-muted block text-xs">
            Tira do topo das telas as abas de análise fina, como Comparar, Simulador, Número mágico
            e Revisão do trimestre. Nada é apagado, e &quot;Ir para…&quot; continua achando todas.
          </span>
        </span>
      </label>
    </section>
  );
}
