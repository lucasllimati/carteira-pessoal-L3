"use client";

import Link from "next/link";
import { useEffect, useRef } from "react";

import { useEssentialOnly } from "@/lib/menu-mode";
import { essentialTabs, sectionTabs } from "@/lib/navigation";

import { ADVANCED, SECTIONS } from "./nav-items";
import { usePortfolio } from "./portfolio-provider";

/**
 * Abas no topo das telas que dividem um item do menu (ex.: Posições | Metas por ativo).
 * São links, não `role=tab`: cada aba é uma página com endereço próprio.
 */
export function SectionTabs({ pathname }: { pathname: string }) {
  const { session } = usePortfolio();
  const essential = useEssentialOnly(session.kind === "signed-in" ? session.account.email : "");
  const all = sectionTabs(pathname, SECTIONS);
  const tabs = all && essential ? essentialTabs(all, pathname, ADVANCED) : all;
  const strip = useRef<HTMLElement>(null);
  // No celular a faixa rola (sem barra); no computador as abas quebram de linha se faltar espaço.
  // Nada passa da altura da faixa: 1px a mais já criava uma mini rolagem.
  // A aba aberta começa à vista, sem mover a página.
  useEffect(() => {
    const open = strip.current?.querySelector<HTMLElement>("[aria-current=page]");
    if (strip.current && open)
      strip.current.scrollLeft = open.offsetLeft - strip.current.offsetLeft;
  }, [pathname]);
  // Uma aba só não é escolha.
  if (!tabs || tabs.length < 2) return null;
  return (
    <nav
      ref={strip}
      aria-label="Telas desta seção"
      className="border-line tabs-strip mb-6 flex gap-1 overflow-x-auto overflow-y-hidden border-b sm:flex-wrap sm:overflow-visible print:hidden"
    >
      {tabs.map((tab) => {
        const active = tab.href === pathname;
        return (
          <Link
            key={tab.href}
            href={tab.href}
            aria-current={active ? "page" : undefined}
            className={`focus-visible:outline-brand flex min-h-11 shrink-0 items-center border-b-2 px-3 text-sm font-medium whitespace-nowrap focus-visible:outline-2 focus-visible:-outline-offset-2 sm:min-h-10 ${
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
