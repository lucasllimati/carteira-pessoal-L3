"use client";

import { useEffect, useRef } from "react";

import { idleMinutes, isIdle, sharedActivity, writeSharedActivity } from "@/lib/privacy-prefs";

import { usePortfolio } from "./portfolio-provider";

const CHECK_EVERY_MS = 15_000;
/** Movimento contínuo (mouse, rolagem) não precisa ser anotado a cada pixel. */
const NOTE_EVERY_MS = 1_000;
const SHARE_EVERY_MS = 5_000;
const ACTIVITY_EVENTS = ["pointerdown", "pointermove", "keydown", "scroll", "touchstart", "wheel"];

/**
 * Sai da conta (de verdade, no servidor) quando a pessoa fica parada o tempo que escolheu em
 * Conta. Sem escolha, não faz nada. O tempo parado é medido pela hora do relógio: computador
 * suspenso conta como parado, e a primeira tecla depois de acordar não "salva" uma sessão
 * que já passou do limite. Outra aba em uso, deste navegador, também mantém esta ativa.
 * Não desenha nada.
 */
export function IdleSignOut({ email }: { email: string }) {
  const { signOut } = usePortfolio();
  const signOutRef = useRef(signOut);
  useEffect(() => {
    signOutRef.current = signOut;
  }, [signOut]);

  useEffect(() => {
    let last = Date.now();
    let shared = 0;
    let leaving = false;
    let retry: number | undefined;

    /**
     * Venceu o prazo? Então sai. Uma tentativa só: enquanto a tela troca para o login, mais
     * toques não repetem o pedido; sem rede (a saída não acontece), tenta de novo depois.
     */
    const check = (now: number): boolean => {
      const minutes = idleMinutes(email);
      if (minutes === 0 || leaving) return false;
      if (!isIdle(Math.max(last, sharedActivity()), now, minutes)) return false;
      leaving = true;
      void signOutRef.current("idle").finally(() => {
        retry = window.setTimeout(() => {
          leaving = false;
        }, CHECK_EVERY_MS);
      });
      return true;
    };

    const onActivity = () => {
      const now = Date.now();
      if (now - last < NOTE_EVERY_MS) return;
      if (check(now)) return;
      last = now;
      if (idleMinutes(email) > 0 && now - shared >= SHARE_EVERY_MS) {
        writeSharedActivity(now);
        shared = now;
      }
    };
    const onVisible = () => {
      if (!document.hidden) check(Date.now());
    };

    for (const name of ACTIVITY_EVENTS) {
      window.addEventListener(name, onActivity, { passive: true });
    }
    document.addEventListener("visibilitychange", onVisible);
    const timer = window.setInterval(() => check(Date.now()), CHECK_EVERY_MS);
    return () => {
      for (const name of ACTIVITY_EVENTS) window.removeEventListener(name, onActivity);
      document.removeEventListener("visibilitychange", onVisible);
      window.clearInterval(timer);
      window.clearTimeout(retry);
    };
  }, [email]);

  return null;
}
