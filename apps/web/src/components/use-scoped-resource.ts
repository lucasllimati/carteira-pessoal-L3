"use client";

import { useCallback, useMemo } from "react";

import { type Resource, useResource } from "./use-resource";

/**
 * `useResource` guarda a resposta anterior até a nova chegar. Quando a tela troca de moeda ou de
 * classe, isso mostraria os números de uma com o nome da outra: aqui, com outro `scope`, volta a
 * "carregando".
 */
export function useScopedResource<T>(load: () => Promise<T>, scope: string) {
  const tagged = useCallback(async () => ({ scope, data: await load() }), [load, scope]);
  const { state, reload } = useResource(tagged);
  const current = useMemo((): Resource<T> => {
    if (state.kind !== "ready") return state;
    return state.data.scope === scope
      ? { kind: "ready", data: state.data.data }
      : { kind: "loading" };
  }, [state, scope]);
  return { state: current, reload };
}
