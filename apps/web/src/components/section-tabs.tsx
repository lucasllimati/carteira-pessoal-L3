"use client";

import Link from "next/link";

import { sectionTabs } from "@/lib/navigation";

import { SECTIONS } from "./nav-items";

/**
 * Abas no topo das telas que dividem um item do menu (ex.: Posições | Metas por ativo).
 * São links, não `role=tab`: cada aba é uma página com endereço próprio.
 */
export function SectionTabs({ pathname }: { pathname: string }) {
  const tabs = sectionTabs(pathname, SECTIONS);
  if (!tabs) return null;
  return (
    <nav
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
