"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import {
  AccountIcon,
  BudgetIcon,
  EyeIcon,
  EyeOffIcon,
  ImportIcon,
  IncomeIcon,
  MoreIcon,
  OverviewIcon,
  PositionsIcon,
  TaxIcon,
} from "./icons";
import { AuthScreen } from "./auth-screen";
import { usePortfolio } from "./portfolio-provider";
import { OfflineBanner, UnavailableScreen } from "./service-status";

type NavItem = {
  href: string;
  label: string;
  Icon: (props: { className?: string }) => React.ReactNode;
  soon?: boolean;
};

const NAV: NavItem[] = [
  { href: "/", label: "Visão geral", Icon: OverviewIcon },
  { href: "/carteira", label: "Posições", Icon: PositionsIcon },
  { href: "/importar", label: "Importar", Icon: ImportIcon },
  { href: "/proventos", label: "Proventos", Icon: IncomeIcon, soon: true },
  { href: "/imposto", label: "Imposto de renda", Icon: TaxIcon, soon: true },
  { href: "/financas", label: "Finanças", Icon: BudgetIcon, soon: true },
];

const MOBILE_NAV: NavItem[] = [
  NAV[0],
  NAV[1],
  NAV[2],
  { href: "/mais", label: "Mais", Icon: MoreIcon },
];

// Fora dos menus, mas com título próprio no topo.
const ACCOUNT_ITEM: NavItem = { href: "/conta", label: "Conta e privacidade", Icon: AccountIcon };

function isActive(pathname: string, href: string): boolean {
  return href === "/" ? pathname === "/" : pathname.startsWith(href);
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const { hidden, toggleHidden, session, signOut, offline } = usePortfolio();
  const current = [...NAV, MOBILE_NAV[3], ACCOUNT_ITEM].find((item) =>
    isActive(pathname, item.href),
  );

  if (session.kind === "checking") {
    return (
      <p className="text-muted grid min-h-screen place-items-center" aria-live="polite">
        Abrindo sua carteira…
      </p>
    );
  }
  if (session.kind === "unavailable") return <UnavailableScreen />;
  if (session.kind === "anonymous") return <AuthScreen />;

  return (
    <div className="flex min-h-screen">
      <a
        href="#conteudo"
        className="focus:bg-surface sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-md focus:px-3 focus:py-2"
      >
        Pular para o conteúdo
      </a>

      <aside className="border-line bg-surface sticky top-0 hidden h-screen w-60 shrink-0 flex-col border-r lg:flex">
        <Link href="/" className="flex items-center gap-2 px-6 pt-7 pb-8">
          <span
            aria-hidden="true"
            className="bg-petrol text-on-petrol grid size-8 place-items-center rounded-lg font-bold"
          >
            C
          </span>
          <span className="text-lg font-semibold tracking-tight">Carteira</span>
        </Link>
        <nav aria-label="Principal" className="flex flex-1 flex-col gap-1 px-3">
          {NAV.map((item) => {
            const active = isActive(pathname, item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={`focus-visible:outline-petrol relative flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium focus-visible:outline-2 ${
                  active ? "bg-mist text-ink" : "text-muted hover:bg-mist/60 hover:text-ink"
                }`}
              >
                {active && (
                  <span
                    aria-hidden="true"
                    className="bg-brass absolute top-2 bottom-2 left-0 w-1 rounded-full"
                  />
                )}
                <item.Icon />
                <span className="flex-1">{item.label}</span>
                {item.soon && (
                  <span className="border-line text-muted rounded-full border px-2 py-0.5 text-[11px]">
                    em breve
                  </span>
                )}
              </Link>
            );
          })}
        </nav>
        <p className="text-muted px-6 pb-6 text-xs leading-relaxed">
          Dados processados no seu computador. Confira valores fiscais com um contador.
        </p>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="border-line bg-bg/90 sticky top-0 z-20 flex items-center justify-between gap-3 border-b px-4 py-3 backdrop-blur sm:px-8">
          <div className="min-w-0">
            <p className="truncate text-base font-semibold">{current?.label ?? "Carteira"}</p>
            <Link
              href={ACCOUNT_ITEM.href}
              aria-label={`Conta e privacidade (${session.account.email})`}
              className="text-muted hover:text-ink focus-visible:outline-petrol -my-1 block truncate py-1 text-xs underline-offset-2 hover:underline focus-visible:outline-2"
            >
              {session.account.email}
            </Link>
          </div>
          <div className="flex shrink-0 items-center gap-2">
            <button
              type="button"
              onClick={toggleHidden}
              aria-pressed={hidden}
              className="border-line bg-surface hover:bg-mist focus-visible:outline-petrol flex shrink-0 items-center gap-2 rounded-lg border px-3 py-2 text-sm font-medium focus-visible:outline-2 focus-visible:outline-offset-2"
            >
              {hidden ? <EyeOffIcon className="size-4" /> : <EyeIcon className="size-4" />}
              <span className="sr-only sm:not-sr-only">
                {hidden ? "Mostrar valores" : "Ocultar valores"}
              </span>
            </button>
            <button
              type="button"
              onClick={() => void signOut()}
              className="text-muted hover:bg-mist hover:text-ink focus-visible:outline-petrol rounded-lg px-3 py-2 text-sm font-medium focus-visible:outline-2 focus-visible:outline-offset-2"
            >
              Sair
            </button>
          </div>
        </header>
        {offline && <OfflineBanner />}

        <main
          id="conteudo"
          className="mx-auto w-full max-w-6xl flex-1 px-4 pt-6 pb-28 sm:px-8 lg:pb-12"
        >
          {children}
        </main>
      </div>

      <nav
        aria-label="Principal"
        className="border-line bg-surface fixed inset-x-0 bottom-0 z-30 grid grid-cols-4 border-t pb-[env(safe-area-inset-bottom)] lg:hidden"
      >
        {MOBILE_NAV.map((item) => {
          const active = isActive(pathname, item.href);
          return (
            <Link
              key={item.href}
              href={item.href}
              aria-current={active ? "page" : undefined}
              className={`flex flex-col items-center gap-1 py-2.5 text-[11px] font-medium ${
                active ? "text-petrol" : "text-muted"
              }`}
            >
              <item.Icon className="size-5" />
              {item.label}
            </Link>
          );
        })}
      </nav>
    </div>
  );
}
