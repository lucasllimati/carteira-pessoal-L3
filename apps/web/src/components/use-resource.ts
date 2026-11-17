"use client";

import { useCallback, useEffect, useState } from "react";

import * as api from "@/lib/api";

import { usePortfolio } from "./portfolio-provider";

/** Estado de um dado carregado pela página (proventos, lançamentos, evolução...). */
export type Resource<T> =
  | { kind: "loading" }
  | { kind: "ready"; data: T }
  | { kind: "error"; message: string; offline: boolean };

/**
 * Carrega um recurso da API ao abrir a página e oferece `reload` (depois de uma
 * mudança). Sessão expirada leva ao login pela moldura; servidor fora do ar vira
 * erro com `offline`, para a tela mostrar o aviso certo. `load` precisa ser estável
 * (uma função do `lib/api`).
 */
export function useResource<T>(load: () => Promise<T>) {
  const { retry } = usePortfolio();
  const [state, setState] = useState<Resource<T>>({ kind: "loading" });

  const reload = useCallback(async () => {
    try {
      const data = await load();
      setState({ kind: "ready", data });
    } catch (error) {
      if (error instanceof api.UnauthorizedError) {
        await retry();
        return;
      }
      setState({
        kind: "error",
        message: error instanceof Error ? error.message : "Erro inesperado.",
        offline: error instanceof api.ServiceUnavailableError,
      });
    }
  }, [load, retry]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- busca ao montar; o estado só muda depois da resposta da API
    void reload();
  }, [reload]);

  return { state, reload };
}
