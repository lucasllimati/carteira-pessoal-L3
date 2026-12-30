import type { ReactNode } from "react";

import { ChevronRightIcon } from "./icons";
import { SUBTITLE } from "./ui";

/**
 * Seção secundária recolhida numa linha, em qualquer largura: o nome, o que ela responde e a
 * seta. É o `details` do navegador: abre com clique, Enter ou espaço, e a busca da página acha
 * o que está dentro.
 */
export function Fold({
  id,
  title,
  hint,
  children,
}: {
  id: string;
  title: string;
  hint: ReactNode;
  children: ReactNode;
}) {
  return (
    <details className="group bg-surface rounded-2xl">
      <summary className="focus-visible:outline-brand flex min-h-14 cursor-pointer list-none items-center gap-3 rounded-2xl px-5 py-3 focus-visible:outline-2 sm:px-6 [&::-webkit-details-marker]:hidden">
        <span className="min-w-0 flex-1 sm:flex sm:items-baseline sm:gap-3">
          <h2 id={id} className="font-display text-lg font-semibold">
            {title}
          </h2>
          <span className={`${SUBTITLE} block`}>{hint}</span>
        </span>
        <ChevronRightIcon className="text-muted size-5 shrink-0 transition-transform group-open:rotate-90 motion-reduce:transition-none" />
      </summary>
      <div className="flex flex-col gap-4 px-5 pt-1 pb-5 sm:px-6 sm:pb-6">{children}</div>
    </details>
  );
}
