"use client";

import Link from "next/link";
import { useRef } from "react";

import { isEntryActive } from "@/lib/navigation";

import { ACCOUNT, ADMIN, GLOSSARY, type NavItem, PORTFOLIOS, TRASH } from "./nav-items";
import { SignOutButton } from "./sign-out-button";
import { ThemeCycleButton } from "./theme-picker";

const ROW =
  "hover:bg-mist focus-visible:outline-brand flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-sm focus-visible:outline-2";

/** O que é da conta e de ajuda: usado de vez em quando, por isso fora da barra lateral. */
export function accountItems(admin: boolean): NavItem[] {
  return [PORTFOLIOS, GLOSSARY, TRASH, ...(admin ? [ADMIN] : []), ACCOUNT];
}

/**
 * Menu do avatar, no canto do cabeçalho: carteiras, glossário, lixeira, tema, conta e sair. O
 * `popover` do navegador fecha com Esc ou toque fora e devolve o foco ao botão. No celular,
 * tudo isto está em "Mais".
 */
export function AccountMenu({
  email,
  admin,
  pathname,
}: {
  email: string;
  admin: boolean;
  pathname: string;
}) {
  const panel = useRef<HTMLDivElement>(null);
  const close = () => panel.current?.hidePopover();
  return (
    <>
      <button
        type="button"
        popoverTarget="menu-da-conta"
        aria-label={`Sua conta e ajuda (${email})`}
        className="bg-mist text-ink hover:ring-line focus-visible:outline-brand hidden size-9 shrink-0 place-items-center rounded-full text-sm font-semibold hover:ring-2 focus-visible:outline-2 focus-visible:outline-offset-2 sm:grid"
      >
        {email.trim().charAt(0).toUpperCase() || "?"}
      </button>
      <div
        ref={panel}
        id="menu-da-conta"
        popover="auto"
        className="border-line bg-surface text-ink fixed inset-auto top-16 right-4 m-0 w-72 rounded-2xl border p-2 shadow-xl lg:right-8"
      >
        <p className="text-muted truncate px-3 pt-1.5 pb-2 text-xs">{email}</p>
        <nav aria-label="Sua conta e ajuda">
          <ul>
            {accountItems(admin).map((item) => (
              <li key={item.href}>
                <Link
                  href={item.href}
                  onClick={close}
                  aria-current={isEntryActive(pathname, item) ? "page" : undefined}
                  className={`${ROW} aria-[current=page]:bg-mist`}
                >
                  <item.Icon className="text-muted size-5" />
                  <span className="font-medium">{item.label}</span>
                </Link>
              </li>
            ))}
          </ul>
        </nav>
        <div className="border-line mt-1 border-t pt-1">
          <ThemeCycleButton className="hover:bg-mist w-full" />
          <SignOutButton className={ROW} />
        </div>
      </div>
    </>
  );
}
