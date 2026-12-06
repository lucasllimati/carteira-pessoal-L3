"use client";

import { useCallback, useSyncExternalStore } from "react";

import * as api from "@/lib/api";
import { LIMITS_KEY, NO_LIMITS, type Limits } from "@/lib/concentration";

// Os limites moram no servidor (a pessoa os vê em qualquer aparelho e o plano de aporte os
// usa). O cache abaixo vale só enquanto há uma tela usando e é zerado ao sair; `generation`
// descarta respostas atrasadas de quem já saiu (outra pessoa pode entrar neste navegador).
let current: Limits = NO_LIMITS;
let generation = 0;
const listeners = new Set<() => void>();

function publish(next: Limits) {
  current = next;
  listeners.forEach((listener) => listener());
}

function fromServer(data: api.ConcentrationLimits): Limits {
  return { asset: data.asset_pct, class: data.class_pct };
}

function toServer(limits: Limits): api.ConcentrationLimits {
  return { asset_pct: limits.asset, class_pct: limits.class };
}

/** O limite antigo, guardado no navegador sem dono, é apagado: não sobe para conta alguma. */
function forgetLegacy() {
  try {
    window.localStorage.removeItem(LIMITS_KEY);
  } catch {
    // armazenamento bloqueado: nada a limpar
  }
}

async function load() {
  const mine = generation;
  try {
    const server = fromServer(await api.getConcentrationLimits());
    if (mine === generation) publish(server);
  } catch {
    if (mine === generation) publish(NO_LIMITS); // sem rede ou sessão: nada é apontado
  }
}

function subscribe(onChange: () => void) {
  if (listeners.size === 0) {
    forgetLegacy();
    void load();
  }
  listeners.add(onChange);
  return () => {
    listeners.delete(onChange);
    if (listeners.size === 0) {
      generation += 1;
      current = NO_LIMITS;
    }
  };
}

/** Limites de concentração da pessoa (guardados no servidor). */
export function useConcentrationLimits(): Limits {
  return useSyncExternalStore(
    subscribe,
    () => current,
    () => NO_LIMITS,
  );
}

export function useSaveConcentrationLimits() {
  return useCallback((limits: Limits) => {
    publish(limits);
    api.putConcentrationLimits(toServer(limits)).catch(() => void load());
  }, []);
}
