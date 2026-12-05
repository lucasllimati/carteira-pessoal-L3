"use client";

import { useCallback, useSyncExternalStore } from "react";

import { LIMITS_KEY, readLimits, type Limits } from "@/lib/concentration";

const CHANGED = "carteira:concentration-changed";

function stored(): string | null {
  try {
    return window.localStorage.getItem(LIMITS_KEY);
  } catch {
    return null;
  }
}

function subscribe(onChange: () => void) {
  window.addEventListener(CHANGED, onChange);
  window.addEventListener("storage", onChange);
  return () => {
    window.removeEventListener(CHANGED, onChange);
    window.removeEventListener("storage", onChange);
  };
}

/** Limites de concentração guardados neste navegador (preferência de interface). */
export function useConcentrationLimits(): Limits {
  const text = useSyncExternalStore(subscribe, stored, () => null);
  return readLimits(text);
}

export function useSaveConcentrationLimits() {
  return useCallback((limits: Limits) => {
    try {
      window.localStorage.setItem(LIMITS_KEY, JSON.stringify(limits));
    } catch {
      // armazenamento bloqueado: o limite não é lembrado
    }
    window.dispatchEvent(new Event(CHANGED));
  }, []);
}
