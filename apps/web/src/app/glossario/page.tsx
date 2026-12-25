import type { Metadata } from "next";

import { GlossaryList } from "@/components/glossary";
import { CARD } from "@/components/ui";

// Só aparece com sessão, como as outras telas da moldura.
export const instant = false;

export const metadata: Metadata = { title: "Glossário" };

/** Todos os termos do app num lugar só, em ordem alfabética. */
export default function GlossaryPage() {
  return (
    <section aria-labelledby="glossario" className={CARD}>
      <h1 id="glossario" className="font-display text-lg font-semibold">
        O que cada termo quer dizer
      </h1>
      <GlossaryList />
    </section>
  );
}
