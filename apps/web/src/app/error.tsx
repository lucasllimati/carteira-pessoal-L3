"use client";

import { useEffect } from "react";

import { ErrorPanel } from "@/components/error-panel";
import { errorReference } from "@/lib/error-page";

/**
 * Erro de renderização em qualquer tela: a moldura (menu, cabeçalho) continua de pé e só o
 * conteúdo é trocado. Sem isso, o Next mostra a página padrão dele, em inglês e sem o menu.
 */
export default function Error({ error, retry }: { error: unknown; retry: () => void }) {
  useEffect(() => {
    // Só no console do navegador desta pessoa; nada é enviado a lugar nenhum.
    console.error(error);
  }, [error]);
  return <ErrorPanel reference={errorReference(error)} onRetry={retry} />;
}
