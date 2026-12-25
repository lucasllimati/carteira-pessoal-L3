"use client";

import Link from "next/link";
import { useState } from "react";

import { usePortfolio } from "@/components/portfolio-provider";
import { CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import type { Irpf } from "@/lib/api";
import { type ChecklistItem, irpfChecklist, PAPERS, PAPERS_KEY } from "@/lib/irpf-checklist";
import { readOwn, writeOwn } from "@/lib/person-store";

/** "O que falta para declarar" (ideia D2), no topo da aba Declaração. */
export function IrpfChecklistCard({
  irpf,
  onTab,
}: {
  irpf: Irpf;
  onTab: (tab: "monthly" | "foreign") => void;
}) {
  const { session } = usePortfolio();
  const email = session.kind === "signed-in" ? session.account.email : "";
  return (
    <section aria-labelledby="lista-irpf" className={CARD}>
      <div>
        <h2 id="lista-irpf" className={CARD_TITLE}>
          O que falta para declarar
        </h2>
        <p className={SUBTITLE}>
          O que o app já tem de {irpf.year} e os papéis que só você pode juntar.
        </p>
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <ChecklistItems items={irpfChecklist(irpf)} onTab={onTab} />
        <Papers key={irpf.year} storageKey={`${PAPERS_KEY}:${irpf.year}`} email={email} />
      </div>
    </section>
  );
}

const GO =
  "text-brand focus-visible:outline-brand rounded font-medium underline-offset-4 hover:underline focus-visible:outline-2";

export function ChecklistItems({
  items,
  onTab,
}: {
  items: ChecklistItem[];
  onTab: (tab: "monthly" | "foreign") => void;
}) {
  return (
    <div className="flex flex-col gap-2">
      <h3 className="font-semibold">No app</h3>
      {items.length === 0 ? (
        <p className="text-muted text-sm">Nada da bolsa para declarar neste ano.</p>
      ) : (
        <ul className="divide-line divide-y text-sm">
          {items.map((item) => (
            <li key={item.key} className="flex items-start gap-3 py-2.5">
              <span
                aria-hidden="true"
                className={`mt-0.5 font-semibold ${item.state === "ready" ? "text-gain" : "text-warn-ink"}`}
              >
                {item.state === "ready" ? "✓" : "!"}
              </span>
              <span className="min-w-0 flex-1">
                <span className="font-medium">{item.label}</span>
                <span className="text-muted block">
                  <span className="sr-only">
                    {item.state === "ready" ? "Pronto: " : "Conferir: "}
                  </span>
                  {item.detail}
                </span>
              </span>
              {item.tab ? (
                <button
                  type="button"
                  onClick={() => onTab(item.tab!)}
                  aria-label={`Ver ${item.label}`}
                  className={GO}
                >
                  Ver
                </button>
              ) : (
                item.href && (
                  <Link href={item.href} aria-label={`Ver ${item.label}`} className={GO}>
                    Ver
                  </Link>
                )
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function Papers({ storageKey, email }: { storageKey: string; email: string }) {
  // A aba só monta no navegador, depois que a declaração chega.
  const [done, setDone] = useState(() => new Set((readOwn(storageKey, email) ?? "").split(",")));
  function toggle(key: string) {
    const next = new Set(done);
    if (!next.delete(key)) next.add(key);
    writeOwn(storageKey, email, [...next].filter(Boolean).join(","));
    setDone(next);
  }
  return (
    <fieldset className="flex flex-col gap-1 text-sm">
      <legend className="mb-1 font-semibold">Para você juntar</legend>
      {PAPERS.map((paper) => (
        <label key={paper.key} className="flex min-h-11 items-center gap-3 sm:min-h-9">
          <input
            type="checkbox"
            checked={done.has(paper.key)}
            onChange={() => toggle(paper.key)}
            className="accent-brand size-4 shrink-0"
          />
          {paper.label}
        </label>
      ))}
      <p className="text-muted text-xs">As marcas ficam só neste navegador.</p>
    </fieldset>
  );
}
