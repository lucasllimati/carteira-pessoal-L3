"use client";

import { useCallback, useState } from "react";

import { count } from "@/lib/plural";

/**
 * Os avisos do mês num lugar só, fechados e contados. Cada aviso decide sozinho se aparece (e
 * alguns só depois de carregar), então a conta sai do que foi parar na tela.
 */
export function Notices({ children }: { children: React.ReactNode }) {
  const [shown, setShown] = useState(0);
  const watch = useCallback((body: HTMLDivElement | null) => {
    if (!body) return;
    const read = () => setShown(body.childElementCount);
    read();
    const observer = new MutationObserver(read);
    observer.observe(body, { childList: true });
    return () => observer.disconnect();
  }, []);
  return (
    <details hidden={shown === 0}>
      <summary className="bg-surface focus-visible:outline-brand flex min-h-11 cursor-pointer items-center justify-between gap-3 rounded-2xl px-5 py-3 text-sm font-medium focus-visible:outline-2">
        <span className="mr-auto">{count(shown, "aviso", "avisos")} para conferir</span>
      </summary>
      <div ref={watch} className="mt-3 flex flex-col gap-3">
        {children}
      </div>
    </details>
  );
}
