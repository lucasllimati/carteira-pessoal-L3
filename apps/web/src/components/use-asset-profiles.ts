"use client";

import { useEffect, useRef } from "react";

import * as api from "@/lib/api";

import { useResource } from "./use-resource";

/**
 * O cadastro dos ativos (ADR 0012) e, uma vez por visita, a gestora e o administrador dos
 * FIIs pela CVM: os arquivos são públicos e baixados inteiros (nada da carteira sai) e só
 * o que está vazio é preenchido. Usado pela Distribuição (Análise → Risco) e pela tela
 * Cadastro dos ativos (Posições).
 */
export function useAssetProfiles() {
  const profiles = useResource(api.getAssetProfiles);
  const triedCvm = useRef(false);
  const { state, reload } = profiles;
  useEffect(() => {
    if (state.kind !== "ready" || triedCvm.current) return;
    const lacking = state.data.some(
      (item) =>
        item.asset_class === "fiis" &&
        item.currency === "BRL" &&
        (!item.manager || !item.administrator || !item.sector || !item.segment),
    );
    if (!lacking) return;
    triedCvm.current = true;
    void api
      .suggestAssetProfiles("cvm")
      .then((result) =>
        result.funds_filled > 0 || result.fund_types_filled > 0 ? reload() : undefined,
      )
      .catch(() => undefined); // sem a CVM agora: a pessoa ainda pode clicar no cadastro
  }, [state, reload]);
  return profiles;
}
