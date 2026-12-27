"use client";

import Link from "next/link";

import { AccountIcon } from "@/components/icons";
import { BudgetMenuBadge } from "@/components/budget-attention";
import { DarfMenuBadge } from "@/components/darf-attention";
import { PendingMenuBadge } from "@/components/pending-attention";
import { PriceAlertBadge } from "@/components/price-alert-badge";
import {
  ADMIN,
  GLOSSARY,
  GROUPS,
  mobileBar,
  PORTFOLIOS,
  TRASH,
  type NavItem,
} from "@/components/nav-items";
import { usePortfolio } from "@/components/portfolio-provider";
import { useOnlySpending } from "@/lib/menu-mode";
import { SignOutButton } from "@/components/sign-out-button";
import { ThemeCycleButton } from "@/components/theme-picker";

const LIST = "bg-surface divide-line flex flex-col divide-y overflow-hidden rounded-2xl";
const ROW =
  "hover:bg-mist focus-visible:outline-brand flex w-full items-center gap-3 px-4 py-4 focus-visible:outline-2 focus-visible:-outline-offset-2";

/**
 * O que já está na barra de baixo não se repete aqui; o dia a dia vem primeiro (é o uso
 * diário). Em "só gastos" os investimentos continuam aqui, no fim, para quem precisar.
 */
function sectionsFor(onlySpending: boolean) {
  const bar = mobileBar(onlySpending);
  const inBar = new Set([...bar.left, ...bar.right].map((item) => item.href));
  return [...GROUPS]
    .filter((group) => group.label)
    .sort((a, b) => Number(b.label === "Dia a dia") - Number(a.label === "Dia a dia"))
    .map((group) => ({
      label: group.label as string,
      items: group.items.filter((item) => !inBar.has(item.href)),
    }));
}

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
      {item.href === "/pendencias" && <PendingMenuBadge />}
      {item.href === "/analise" && <PriceAlertBadge />}
    </Link>
  );
}

/** Menu do celular: as seções que não cabem na barra inferior e a conta. */
export function MoreMenu() {
  const { session } = usePortfolio();
  const email = session.kind === "signed-in" ? session.account.email : "";
  const sections = sectionsFor(useOnlySpending(email));
  return (
    <nav aria-label="Outras seções" className="flex flex-col gap-6">
      <h1 className="sr-only">Mais</h1>
      {sections.map((section, index) => (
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
            <Row item={TRASH} />
          </li>
          {session.kind === "signed-in" && session.account.admin && (
            <li>
              <Row item={ADMIN} />
            </li>
          )}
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
