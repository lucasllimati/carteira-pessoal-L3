"use client";

import { useEffect, useState } from "react";

import { usePortfolio } from "@/components/portfolio-provider";
import { type Resource, useResource } from "@/components/use-resource";
import * as api from "@/lib/api";

const isLocked = (error: unknown): boolean =>
  error instanceof api.ApiError && error.code === api.ADMIN_LOCKED_CODE;

export type Outcome = { kind: "idle" | "busy" } | { kind: "done" | "error"; message: string };

/** Uma ação da tela, com o resultado para mostrar. Tela vencida: volta a pedir a senha. */
export function useAdminAction(onLocked: () => void) {
  const { retry } = usePortfolio();
  const [outcome, setOutcome] = useState<Outcome>({ kind: "idle" });
  const run = async (action: () => Promise<string>) => {
    setOutcome({ kind: "busy" });
    try {
      setOutcome({ kind: "done", message: await action() });
    } catch (error) {
      if (isLocked(error)) return onLocked();
      setOutcome({
        kind: "error",
        message: error instanceof Error ? error.message : "Erro inesperado.",
      });
      if (error instanceof api.UnauthorizedError) await retry();
    }
  };
  return { outcome, run, busy: outcome.kind === "busy" };
}

/** Como `useResource`, mas a tela vencida volta ao pedido de senha em vez de virar erro. */
export function useAdminResource<T>(
  load: () => Promise<T>,
  onLocked: () => void,
): { state: Resource<T>; reload: () => Promise<void> } {
  const [guarded] = useState(() => async () => {
    try {
      return { locked: false as const, data: await load() };
    } catch (error) {
      if (isLocked(error)) return { locked: true as const };
      throw error;
    }
  });
  const { state, reload } = useResource(guarded);
  const locked = state.kind === "ready" && state.data.locked;
  useEffect(() => {
    if (locked) onLocked();
  }, [locked, onLocked]);
  if (state.kind !== "ready") return { state, reload };
  if (state.data.locked) return { state: { kind: "loading" }, reload };
  return { state: { kind: "ready", data: state.data.data }, reload };
}
