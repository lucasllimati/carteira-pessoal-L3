"use client";

import Link from "next/link";

import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";

/** Quem recebeu uma carteira compartilhada fica sabendo sem precisar procurar em Família.
 * Falha ao carregar não mostra nada: é só um atalho. */
export function SharedNotice() {
  const shares = useResource(api.getShares);
  if (shares.state.kind !== "ready" || shares.state.data.received.length === 0) return null;
  const count = shares.state.data.received.length;
  return (
    <p className="bg-surface rounded-2xl p-4 text-sm">
      {count === 1
        ? "Alguém compartilhou uma carteira com você."
        : `${count} carteiras foram compartilhadas com você.`}{" "}
      <Link href="/familia" className="text-brand font-medium underline underline-offset-4">
        Ver em Família
      </Link>
    </p>
  );
}
