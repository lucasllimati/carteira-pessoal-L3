"use client";

import { useSyncExternalStore } from "react";

import { CARD, CARD_TITLE } from "@/components/ui";

/** Passos para ter a Carteira como app na tela inicial do celular (ou do computador). */
export const INSTALL_STEPS = [
  {
    device: "iPhone ou iPad",
    steps: [
      "Abra a Carteira no Safari.",
      "Toque em Compartilhar e depois em “Adicionar à Tela de Início”.",
      "Confirme o nome “Carteira”. O ícone aparece na tela inicial.",
    ],
  },
  {
    device: "Android",
    steps: [
      "Abra a Carteira no Chrome.",
      "Toque nos três pontos e em “Instalar app” (ou “Adicionar à tela inicial”).",
      "Confirme. O ícone aparece na tela inicial.",
    ],
  },
  {
    device: "Computador",
    steps: [
      "No Chrome ou no Edge, clique no ícone de instalar na barra de endereço, ou em “Instalar app” no menu.",
    ],
  },
] as const;

/**
 * "Instalar no celular": a Carteira abre em tela cheia, com ícone e nome próprios. É o mesmo
 * site (nenhum dado da carteira fica guardado para usar sem internet, e ele precisa falar com o servidor). O celular só
 * instala por um endereço https, então avisa quando a tela foi aberta por um que não é.
 */
export function InstallCard() {
  // No servidor vale "seguro" (sem aviso); o navegador corrige depois de montar.
  const secure = useSyncExternalStore(
    () => () => undefined,
    () => window.isSecureContext,
    () => true,
  );
  return <InstallSteps secure={secure} />;
}

export function InstallSteps({ secure }: { secure: boolean }) {
  return (
    <section aria-labelledby="instalar-celular" className={CARD}>
      <h2 id="instalar-celular" className={CARD_TITLE}>
        Instalar no celular
      </h2>
      <p className="text-muted text-sm">
        Deixe a Carteira na tela inicial, como um app: abre em tela cheia, sem digitar o endereço. É
        o mesmo site: nenhum dado da carteira fica guardado para usar sem internet, e é preciso
        estar conectado.
      </p>
      {!secure && (
        <p role="note" className="bg-warn-bg text-warn-ink rounded-xl p-3 text-sm">
          Esta tela foi aberta por um endereço sem https, e o celular só instala por https. Peça a
          quem cuida do app o endereço seguro.
        </p>
      )}
      <div className="grid gap-4 md:grid-cols-3">
        {INSTALL_STEPS.map((item) => (
          <div key={item.device} className="flex flex-col gap-1.5">
            <h3 className="text-sm font-semibold">{item.device}</h3>
            <ol className="text-muted list-decimal pl-5 text-sm">
              {item.steps.map((step) => (
                <li key={step}>{step}</li>
              ))}
            </ol>
          </div>
        ))}
      </div>
    </section>
  );
}
