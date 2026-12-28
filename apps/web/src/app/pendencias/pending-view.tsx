"use client";

import Link from "next/link";
import { useCallback, useState } from "react";

import { Skeleton } from "@/components/card";
import { useDarfAttention } from "@/components/darf-attention";
import { usePublishPending } from "@/components/pending-attention";
import { usePortfolio } from "@/components/portfolio-provider";
import { BTN_SECONDARY, CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import { useScopedResource } from "@/components/use-scoped-resource";
import { type PendingGroup, pendingCount } from "@/lib/pending";
import { count } from "@/lib/plural";

import { buildPending, loadPending } from "./load";

/** Tudo o que espera uma resposta, com o caminho para resolver ao lado. */
export function PendingView() {
  const { data, quotes, hidden, session, activePortfolioId } = usePortfolio();
  const email = session.kind === "signed-in" ? session.account.email : "";
  const publish = usePublishPending();
  const read = useCallback(async () => {
    const found = await loadPending(quotes, email);
    publish(activePortfolioId, quotes, email, found);
    return found;
  }, [quotes, email, activePortfolioId, publish]);
  const { state } = useScopedResource(read, `${activePortfolioId ?? ""}|${quotes}|${email}`);
  const darf = useDarfAttention();
  const [now] = useState(() => new Date());
  if (state.kind === "loading")
    return <Skeleton label="Juntando as pendências…" className="h-[32rem]" />;
  if (state.kind === "error")
    return (
      <p role="alert" className="text-loss text-sm">
        {state.message}
      </p>
    );
  const found = state.data;
  const darfs = darf ? [...darf.past, ...darf.upcoming] : [];
  const groups = buildPending(found, { darfs, data, quotes, hidden, now });
  return <PendingList groups={groups} failed={found.failed} quotes={quotes} />;
}

export function PendingList({
  groups,
  failed,
  quotes,
}: {
  groups: PendingGroup[];
  failed: string[];
  quotes: boolean;
}) {
  const total = pendingCount(groups);
  return (
    <div className="flex flex-col gap-5">
      <h1 className="sr-only">Pendências</h1>
      <p className="text-muted text-sm">
        {total > 0
          ? `${count(total, "pendência")}: o que espera uma resposta sua, num lugar só.`
          : failed.length > 0
            ? "Nada pendente no que deu para conferir."
            : "Nada pendente. Tudo em dia."}
        {!quotes && " Com as cotações desligadas, preços e eventos da B3 não são conferidos."}
      </p>
      {groups.map((group) => (
        <section key={group.id} aria-labelledby={`pendencias-${group.id}`} className={CARD}>
          <h2 id={`pendencias-${group.id}`} className={CARD_TITLE}>
            {group.title}
          </h2>
          <ul className="divide-line divide-y">
            {group.items.map((item) => (
              <li key={item.id} className="flex flex-wrap items-center gap-3 py-3 text-sm">
                <span className="min-w-0 flex-1 basis-56">
                  <span className="font-medium break-words">{item.text}</span>
                  {item.detail && (
                    <span className="text-muted block break-words">{item.detail}</span>
                  )}
                </span>
                <Link
                  href={item.href}
                  aria-label={`${item.action}: ${item.text}`}
                  className={BTN_SECONDARY}
                >
                  {item.action}
                </Link>
              </li>
            ))}
          </ul>
        </section>
      ))}
      {failed.length > 0 && (
        <p role="status" className={SUBTITLE}>
          Não deu para conferir agora: {failed.join(", ")}. Abra a tela de novo em alguns minutos.
        </p>
      )}
    </div>
  );
}
