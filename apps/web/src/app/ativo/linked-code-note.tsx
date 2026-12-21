"use client";

import Link from "next/link";

import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";

/**
 * Num recibo ou direito de subscrição (HGLG13), aponta para o ativo principal (HGLG11),
 * onde o rendimento pro rata conta junto (ADR 0029). Some sem agrupamento.
 */
export function LinkedCodeNote({ ticker }: { ticker: string }) {
  const groups = useResource(api.listAssetGroups);
  if (groups.state.kind !== "ready") return null;
  const group = groups.state.data.find((item) => item.ticker === ticker);
  if (!group || group.parent === ticker) return null;
  return (
    <p className="bg-mist rounded-xl px-4 py-3 text-sm">
      {ticker} está ligado a{" "}
      <Link
        href={`/ativo?codigo=${encodeURIComponent(group.parent)}`}
        className="text-brand font-semibold underline"
      >
        {group.parent}
      </Link>
      : os proventos deste código contam junto com os de {group.parent} (rendimento de subscrição),
      e a quantidade de cada pagamento é conferida com os recibos ou direitos que você tinha. Para
      mudar o vínculo, use{" "}
      <Link href="/cadastro" className="text-brand font-semibold underline">
        Cadastro dos ativos
      </Link>
      .
    </p>
  );
}
