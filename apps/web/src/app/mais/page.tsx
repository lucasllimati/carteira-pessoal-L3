import type { Metadata } from "next";
import Link from "next/link";

import { AccountIcon } from "@/components/icons";
import { BudgetMenuBadge } from "@/components/budget-attention";
import { DarfMenuBadge } from "@/components/darf-attention";
import { PriceAlertBadge } from "@/components/price-alert-badge";
import {
  GLOSSARY,
  GROUPS,
  MOBILE_LEFT,
  MOBILE_RIGHT,
  PORTFOLIOS,
  type NavItem,
} from "@/components/nav-items";
import { SignOutButton } from "@/components/sign-out-button";
import { ThemeCycleButton } from "@/components/theme-picker";

// Só aparece com sessão (a moldura mostra login/indisponível no lugar): validação de
// navegação instantânea do Next não se aplica a páginas protegidas por login.
export const instant = false;

export const metadata: Metadata = { title: "Mais" };

const LIST = "bg-surface divide-line flex flex-col divide-y overflow-hidden rounded-2xl";
const ROW =
  "hover:bg-mist focus-visible:outline-brand flex w-full items-center gap-3 px-4 py-4 focus-visible:outline-2 focus-visible:-outline-offset-2";

// O que já está na barra de baixo (Início, Finanças, Posições) não se repete aqui.
const IN_BAR = new Set([...MOBILE_LEFT, ...MOBILE_RIGHT].map((item) => item.href));
// Mesma ordem da barra lateral do computador, com o dia a dia primeiro (é o uso diário).
const SECTIONS = [...GROUPS]
  .filter((group) => group.label)
  .sort((a, b) => Number(b.label === "Dia a dia") - Number(a.label === "Dia a dia"))
  .map((group) => ({
    label: group.label as string,
    items: group.items.filter((item) => !IN_BAR.has(item.href)),
  }));

function Row({ item }: { item: NavItem }) {
  return (
    <Link href={item.href} className={ROW}>
      <item.Icon className="text-muted size-5 shrink-0" />
      <span className="flex min-w-0 flex-1 flex-col">
        <span className="font-medium">{item.label}</span>
        {item.hint && <span className="text-muted text-sm">{item.hint}</span>}
      </span>
      {item.href === "/imposto" && <DarfMenuBadge />}
      {item.href === "/financas" && <BudgetMenuBadge />}
      {item.href === "/analise" && <PriceAlertBadge />}
    </Link>
  );
}

/** Menu do celular: as seções que não cabem na barra inferior e a conta. */
export default function MaisPage() {
  return (
    <nav aria-label="Outras seções" className="flex flex-col gap-6">
      <h1 className="sr-only">Mais</h1>
      {SECTIONS.map((section, index) => (
        <section
          key={section.label}
          aria-labelledby={`mais-${index}`}
          className="flex flex-col gap-2"
        >
          <h2 id={`mais-${index}`} className="text-muted px-1 text-sm">
            {section.label}
          </h2>
          <ul className={LIST}>
            {section.items.map((item) => (
              <li key={item.href}>
                <Row item={item} />
              </li>
            ))}
          </ul>
        </section>
      ))}
      <section aria-labelledby="mais-conta" className="flex flex-col gap-2">
        <h2 id="mais-conta" className="text-muted px-1 text-sm">
          Sua conta
        </h2>
        <ul className={LIST}>
          <li>
            <Row item={PORTFOLIOS} />
          </li>
          <li>
            <Row item={GLOSSARY} />
          </li>
          <li>
            <Link href="/conta" className={ROW}>
              <AccountIcon className="text-muted size-5" />
              <span className="flex-1 font-medium">Conta e privacidade</span>
            </Link>
          </li>
          <li>
            <ThemeCycleButton className={`${ROW} text-ink rounded-none`} />
          </li>
          <li>
            <SignOutButton className={ROW} />
          </li>
        </ul>
      </section>
    </nav>
  );
}
