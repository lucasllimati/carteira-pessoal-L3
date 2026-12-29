/**
 * "Só gastos" (T6): o menu esconde os investimentos para quem só cuida do dinheiro do dia a
 * dia. É preferência de tela, por pessoa e só neste navegador; nada é apagado, e "Ir para…"
 * continua achando tudo.
 */
import { useSyncExternalStore } from "react";

import { saveStartScreen, ownerTag } from "./start-screen";

const KEY = "carteira:only-spending";
const ESSENTIAL = "carteira:essential";
const CHANGED = "carteira:menu-mode";

export function onlySpending(email: string): boolean {
  try {
    return localStorage.getItem(`${KEY}:${ownerTag(email)}`) === "1";
  } catch {
    return false;
  }
}

/** Liga ou desliga; ligado, o app também passa a abrir em Finanças. */
export function setOnlySpending(email: string, on: boolean): void {
  try {
    localStorage.setItem(`${KEY}:${ownerTag(email)}`, on ? "1" : "0");
  } catch {
    // navegação privada: a escolha não é lembrada
  }
  saveStartScreen(email, on ? "/financas" : "/");
  window.dispatchEvent(new Event(CHANGED));
}

/** "Essencial": as abas de análise fina saem do topo das telas, sem apagar nada. */
export function essentialOnly(email: string): boolean {
  try {
    return localStorage.getItem(`${ESSENTIAL}:${ownerTag(email)}`) === "1";
  } catch {
    return false;
  }
}

export function setEssentialOnly(email: string, on: boolean): void {
  try {
    localStorage.setItem(`${ESSENTIAL}:${ownerTag(email)}`, on ? "1" : "0");
  } catch {
    // navegação privada: a escolha não é lembrada
  }
  window.dispatchEvent(new Event(CHANGED));
}

function subscribe(onChange: () => void): () => void {
  window.addEventListener(CHANGED, onChange);
  window.addEventListener("storage", onChange);
  return () => {
    window.removeEventListener(CHANGED, onChange);
    window.removeEventListener("storage", onChange);
  };
}

export function useOnlySpending(email: string): boolean {
  return useSyncExternalStore(
    subscribe,
    () => onlySpending(email),
    () => false,
  );
}

export function useEssentialOnly(email: string): boolean {
  return useSyncExternalStore(
    subscribe,
    () => essentialOnly(email),
    () => false,
  );
}
