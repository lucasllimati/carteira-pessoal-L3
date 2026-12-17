"use client";

import { useEffect, useRef, useState } from "react";

import * as api from "@/lib/api";
import { missingFields } from "@/lib/profile-table";

import { usePortfolio } from "./portfolio-provider";
import { useResource } from "./use-resource";

type Mode = "local" | "all";

/**
 * O cadastro dos ativos (ADR 0012) e, uma vez por visita, o preenchimento automático do que
 * falta, só no que está vazio. Sem as cotações ligadas, só a lista fixa e os dados abertos da
 * CVM (nada sai do computador); com elas, também a B3 e o Yahoo, que já recebem os códigos.
 * Ligar as cotações no meio da visita roda de novo com tudo. `filling` diz que está rodando
 * (o botão espera, em vez de receber "já está rodando"). Usado pela Distribuição (Análise →
 * Risco) e pela tela Cadastro dos ativos (Posições).
 */
export function useAssetProfiles() {
  const profiles = useResource(api.getAssetProfiles);
  const { quotes } = usePortfolio();
  const tried = useRef(new Set<Mode>());
  const [filling, setFilling] = useState(false);
  const { state, reload } = profiles;
  useEffect(() => {
    if (state.kind !== "ready" || filling) return;
    const mode: Mode = quotes ? "all" : "local";
    if (tried.current.has(mode) || tried.current.has("all")) return;
    const lacking = state.data.some((item) => missingFields(item.asset_class, item).length > 0);
    if (!lacking) return;
    tried.current.add(mode);
    // eslint-disable-next-line react-hooks/set-state-in-effect -- uma vez por modo; o botão espera a resposta
    setFilling(true);
    void api
      .suggestAssetProfiles(mode === "all" ? "todas" : "cvm")
      .then((result) => {
        const filled =
          result.filled + result.companies_filled + result.funds_filled + result.known_filled;
        return filled > 0 ? reload() : undefined;
      })
      .catch(() => undefined) // sem as fontes agora: a pessoa ainda pode clicar no cadastro
      .finally(() => setFilling(false));
  }, [state, reload, quotes, filling]);
  return { ...profiles, filling };
}
