"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import * as api from "@/lib/api";

import { usePortfolio } from "./portfolio-provider";

/** Estado de um dado carregado pela página (proventos, lançamentos, evolução...). */
export type Resource<T> =
  | { kind: "loading" }
  | { kind: "ready"; data: T }
  | { kind: "error"; message: string; offline: boolean };

/**
 * Carrega um recurso da API ao abrir a página e oferece `reload` (depois de uma
 * mudança). Recargas seguidas podem voltar fora de ordem: só a resposta do pedido mais
 * recente vale, então um item recém-excluído não reaparece. Sessão expirada leva ao
 * login pela moldura; servidor fora do ar vira erro com `offline`. `load` precisa ser
 * estável (uma função do `lib/api`).
 */
export function useResource<T>(load: () => Promise<T>) {
  const { retry } = usePortfolio();
  const [state, setState] = useState<Resource<T>>({ kind: "loading" });
  const latest = useRef(0);

  const reload = useCallback(async () => {
    const request = ++latest.current;
    try {
      const data = await load();
      if (request === latest.current) setState({ kind: "ready", data });
    } catch (error) {
      if (request !== latest.current) return;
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
