"use client";

import Link from "next/link";
import { useEffect, useRef } from "react";

import { sectionTabs } from "@/lib/navigation";

import { SECTIONS } from "./nav-items";

/**
 * Abas no topo das telas que dividem um item do menu (ex.: Posições | Metas por ativo).
 * São links, não `role=tab`: cada aba é uma página com endereço próprio.
 */
export function SectionTabs({ pathname }: { pathname: string }) {
  const tabs = sectionTabs(pathname, SECTIONS);
  const strip = useRef<HTMLElement>(null);
  // No celular a faixa rola: a aba aberta começa à vista, sem mover a página.
  useEffect(() => {
    const open = strip.current?.querySelector<HTMLElement>("[aria-current=page]");
    if (strip.current && open)
      strip.current.scrollLeft = open.offsetLeft - strip.current.offsetLeft;
  }, [pathname]);
  if (!tabs) return null;
  return (
    <nav
      ref={strip}
      aria-label="Telas desta seção"
      className="border-line tabs-strip mb-6 flex gap-1 overflow-x-auto border-b print:hidden"
    >
      {tabs.map((tab) => {
        const active = tab.href === pathname;
        return (
          <Link
            key={tab.href}
            href={tab.href}
            aria-current={active ? "page" : undefined}
            className={`focus-visible:outline-brand -mb-px flex min-h-11 shrink-0 items-center border-b-2 px-3 text-sm font-medium whitespace-nowrap focus-visible:outline-2 focus-visible:-outline-offset-2 sm:min-h-10 ${
              active ? "border-accent text-ink" : "text-muted hover:text-ink border-transparent"
            }`}
          >
            {tab.label}
          </Link>
        );
      })}
    </nav>
  );
}
