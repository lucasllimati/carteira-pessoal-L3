"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";

import { isActive } from "@/lib/navigation";

import { AuthScreen } from "./auth-screen";
import { BudgetMenuBadge } from "./budget-attention";
import { DarfAttentionProvider, DarfMenuBadge } from "./darf-attention";
import { BrandMark, Wordmark } from "./brand";
import { GoTo } from "./go-to";
import {
  AccountIcon,
  AnalysisIcon,
  BudgetIcon,
  CalendarIcon,
  EntriesIcon,
  FamilyIcon,
  EyeIcon,
  EyeOffIcon,
  FixedIncomeIcon,
  ImportIcon,
  LendIcon,
  MonthCloseIcon,
  IncomeIcon,
  LogoutIcon,
  MoreIcon,
  OverviewIcon,
  PlusIcon,
  PositionsIcon,
  TargetIcon,
  FlagIcon,
  ReserveIcon,
  TaxIcon,
  WalletIcon,
} from "./icons";
import { Modal } from "./modal";
import { usePortfolio } from "./portfolio-provider";
import { PortfolioSwitcher } from "./portfolio-switcher";
import { OfflineBanner, UnavailableScreen } from "./service-status";
import { ThemeCycleButton } from "./theme-picker";

type NavItem = {
  href: string;
  label: string;
  Icon: (props: { className?: string }) => React.ReactNode;
};

const OVERVIEW: NavItem = { href: "/", label: "Visão geral", Icon: OverviewIcon };
const POSITIONS: NavItem = { href: "/carteira", label: "Posições", Icon: PositionsIcon };
const INCOME: NavItem = { href: "/proventos", label: "Proventos", Icon: IncomeIcon };
const FINANCES: NavItem = { href: "/financas", label: "Finanças", Icon: BudgetIcon };

// Grupos da barra lateral pelo que a pessoa procura: os investimentos (bolsa, renda fixa e
// reserva juntos, que é como ela pensa no patrimônio), o dinheiro do dia a dia e, por fim,
// de onde vêm os dados e com quem ela divide. Um ícone por item, sem repetir.
const GROUPS: { label: string | null; items: NavItem[] }[] = [
  { label: null, items: [OVERVIEW] },
  {
    label: "Investimentos",
    items: [
      POSITIONS,
      { href: "/renda-fixa", label: "Renda fixa e outros", Icon: FixedIncomeIcon },
      { href: "/reserva", label: "Reserva", Icon: ReserveIcon },
      INCOME,
      { href: "/aluguel", label: "Aluguel de ações", Icon: LendIcon },
      { href: "/analise", label: "Análise", Icon: AnalysisIcon },
      { href: "/metas", label: "Metas por ativo", Icon: TargetIcon },
      { href: "/imposto", label: "Imposto de renda", Icon: TaxIcon },
    ],
  },
  {
    label: "Dia a dia",
    items: [
      FINANCES,
      { href: "/agenda", label: "Agenda", Icon: CalendarIcon },
      { href: "/objetivos", label: "Objetivos", Icon: FlagIcon },
      { href: "/fechamento", label: "Fechamento do mês", Icon: MonthCloseIcon },
    ],
  },
  {
    label: "Dados e família",
    items: [
      { href: "/lancamentos", label: "Compras e vendas", Icon: EntriesIcon },
      { href: "/importar", label: "Importar investimentos", Icon: ImportIcon },
      { href: "/carteiras", label: "Carteiras", Icon: WalletIcon },
      { href: "/familia", label: "Família", Icon: FamilyIcon },
    ],
  },
];
const NAV: NavItem[] = GROUPS.flatMap((group) => group.items);

const MORE: NavItem = { href: "/mais", label: "Mais", Icon: MoreIcon };
const ACCOUNT: NavItem = { href: "/conta", label: "Conta e privacidade", Icon: AccountIcon };
// Celular: Início, Finanças, + (adicionar), Posições e Mais (Proventos fica em Mais).
// Pelos itens, não pela posição na lista (que muda quando entra uma tela nova).
const MOBILE_LEFT: NavItem[] = [OVERVIEW, FINANCES];
const MOBILE_RIGHT: NavItem[] = [POSITIONS, MORE];

const ADD_ACTIONS = [
  {
    href: "/financas?aba=lancamentos",
    label: "Gasto ou receita do dia a dia",
    hint: "Em Finanças, lançado à mão",
  },
  {
    href: "/financas?aba=importar",
    label: "Extrato do banco ou fatura",
    hint: "OFX, CSV ou Excel, vários de uma vez",
  },
  {
    href: "/lancamentos?novo=1",
    label: "Nova compra ou venda",
    hint: "Lançar à mão, sem importar arquivo",
  },
  {
    href: "/renda-fixa?novo=1",
    label: "Novo investimento",
    hint: "Renda fixa, Tesouro, cripto, saldo em conta",
  },
  {
    href: "/proventos?novo=1",
    label: "Novo provento",
    hint: "Dividendo, JCP ou rendimento recebido",
  },
  { href: "/importar", label: "Importar investimentos", hint: "Excel da B3 ou modelo CSV" },
  { href: "/aluguel", label: "Nota de empréstimo (aluguel)", hint: "PDF da corretora" },
];

function initialOf(email: string): string {
  return email.trim().charAt(0).toUpperCase() || "?";
}

function ActiveDot() {
  return <span aria-hidden="true" className="bg-accent size-1.5 rounded-full" />;
}

function SideLink({ item, pathname }: { item: NavItem; pathname: string }) {
  const active = isActive(pathname, item.href);
  return (
    <Link
      href={item.href}
      aria-current={active ? "page" : undefined}
      className={`focus-visible:outline-brand flex items-center gap-2.5 rounded-xl px-3 py-2.5 text-sm font-medium focus-visible:outline-2 [@media(max-height:900px)]:py-1.5 ${
        active ? "bg-surface text-ink" : "text-muted hover:bg-surface/60 hover:text-ink"
      }`}
    >
      <item.Icon className="size-[18px]" />
      <span className="flex-1 whitespace-nowrap">{item.label}</span>
      {/* Com selo, o ponto de "página atual" sai: o fundo já marca, e o rótulo cabe numa linha. */}
      {item.href === "/imposto" ? (
        <DarfMenuBadge fallback={active ? <ActiveDot /> : null} />
      ) : item.href === "/financas" ? (
        <BudgetMenuBadge fallback={active ? <ActiveDot /> : null} />
      ) : (
        active && <ActiveDot />
      )}
    </Link>
  );
}

const PUBLIC_PATHS = new Set(["/redefinir-senha"]);

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const { hidden, toggleHidden, session, signOut, offline, activePortfolioId } = usePortfolio();

  // Página pública: o link de redefinição de senha abre sem sessão (e sem a moldura).
  if (PUBLIC_PATHS.has(pathname)) return <>{children}</>;

  if (session.kind === "checking") {
    return (
      <div className="grid min-h-screen place-items-center" role="status">
        <span className="text-muted flex items-center gap-3">
          <BrandMark className="size-7 animate-pulse" />
          Abrindo sua carteira…
        </span>
      </div>
    );
  }
  if (session.kind === "unavailable") return <UnavailableScreen />;
  if (session.kind === "anonymous") return <AuthScreen />;

  const email = session.account.email;
  const current = [...NAV, MORE, ACCOUNT].find((item) => isActive(pathname, item.href));

  return (
    <DarfAttentionProvider>
      <div className="flex min-h-screen">
        <a
          href="#conteudo"
          className="focus:bg-surface sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-md focus:px-3 focus:py-2"
        >
          Pular para o conteúdo
        </a>

        <aside
          aria-label="Menu lateral"
          className="sticky top-0 hidden h-screen w-56 shrink-0 flex-col px-3 py-6 lg:flex print:hidden [@media(max-height:900px)]:py-3"
        >
          <Link
            href="/"
            className="mb-8 px-2 [@media(max-height:900px)]:mb-3"
            aria-label="Carteira: visão geral"
          >
            <Wordmark />
          </Link>
          <nav aria-label="Principal" className="flex flex-1 flex-col overflow-y-auto">
            {GROUPS.map((group) => (
              <div key={group.label ?? "principal"} className="flex flex-col gap-0.5">
                {group.label && (
                  <p className="text-muted mt-6 mb-1.5 px-3 text-xs [@media(max-height:900px)]:mt-3 [@media(max-height:900px)]:mb-0.5">
                    {group.label}
                  </p>
                )}
                {group.items.map((item) => (
                  <SideLink key={item.href} item={item} pathname={pathname} />
                ))}
              </div>
            ))}
          </nav>
          <div className="border-line mt-6 flex flex-col gap-1 border-t pt-4 [@media(max-height:900px)]:mt-2 [@media(max-height:900px)]:gap-0 [@media(max-height:900px)]:pt-2">
            <Link
              href={ACCOUNT.href}
              aria-current={isActive(pathname, ACCOUNT.href) ? "page" : undefined}
              className="hover:bg-surface/60 focus-visible:outline-brand aria-[current=page]:bg-surface flex items-center gap-3 rounded-xl px-2 py-2 focus-visible:outline-2"
            >
              <span
                aria-hidden="true"
                className="bg-mist text-ink grid size-8 shrink-0 place-items-center rounded-full text-sm font-semibold"
              >
                {initialOf(email)}
              </span>
              <span className="min-w-0">
                <span className="block truncate text-sm font-medium">{email}</span>
                <span className="text-muted block text-xs">Conta e privacidade</span>
              </span>
            </Link>
            <button
              type="button"
              onClick={() => void signOut()}
              className="text-muted hover:text-ink focus-visible:outline-brand flex items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium focus-visible:outline-2"
            >
              <LogoutIcon className="size-[18px]" />
              Sair
            </button>
            <ThemeCycleButton />
          </div>
        </aside>

        <div className="flex min-w-0 flex-1 flex-col">
          <header className="bg-bg/85 sticky top-0 z-20 flex w-full max-w-[1600px] items-center justify-between gap-3 px-4 py-3 backdrop-blur sm:px-6 lg:px-8 lg:pt-6 print:hidden">
            <Link href="/" className="hidden sm:block lg:hidden" aria-label="Carteira: visão geral">
              <BrandMark className="size-8" />
            </Link>
            <p className="font-display min-w-0 flex-1 truncate text-lg font-semibold sm:text-xl lg:text-2xl">
              {current?.label ?? "Carteira"}
            </p>
            <div className="flex shrink-0 items-center gap-2">
              <AddButton variant="header" />
              <GoTo items={[...NAV, MORE, ACCOUNT].map(({ href, label }) => ({ href, label }))} />
              <PortfolioSwitcher />
              <button
                type="button"
                onClick={toggleHidden}
                aria-pressed={hidden}
                aria-label="Ocultar valores"
                className="border-line bg-surface hover:bg-mist focus-visible:outline-brand flex items-center gap-2 rounded-full border px-3 py-2 text-sm font-medium focus-visible:outline-2 focus-visible:outline-offset-2"
              >
                {hidden ? <EyeOffIcon className="size-4" /> : <EyeIcon className="size-4" />}
                <span aria-hidden="true" className="hidden sm:inline">
                  {hidden ? "Mostrar valores" : "Ocultar valores"}
                </span>
              </button>
              <Link
                href={ACCOUNT.href}
                aria-label={`Conta e privacidade (${email})`}
                className="bg-mist text-ink focus-visible:outline-brand grid size-9 place-items-center rounded-full text-sm font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 lg:hidden"
              >
                {initialOf(email)}
              </Link>
            </div>
          </header>
          {offline && (
            <div className="print:hidden">
              <OfflineBanner />
            </div>
          )}

          <main
            // Trocar de carteira remonta a página: cada tela recarrega os dados dela. A tela
            // Carteiras não: ela só mostra o que vem do provider e perderia o aviso do que fez.
            key={pathname === "/carteiras" ? pathname : (activePortfolioId ?? "principal")}
            id="conteudo"
            className="w-full max-w-[1600px] flex-1 px-4 pt-4 pb-28 sm:px-6 lg:px-8 lg:pt-6 lg:pb-12"
          >
            {children}
          </main>
        </div>

        <nav
          aria-label="Principal"
          className="border-line bg-surface/95 fixed inset-x-0 bottom-0 z-30 grid grid-cols-5 border-t pb-[env(safe-area-inset-bottom)] backdrop-blur lg:hidden print:hidden"
        >
          {MOBILE_LEFT.map((item) => (
            <MobileLink key={item.href} item={item} pathname={pathname} />
          ))}
          <AddButton />
          {MOBILE_RIGHT.map((item) => (
            <MobileLink key={item.href} item={item} pathname={pathname} />
          ))}
        </nav>
      </div>
    </DarfAttentionProvider>
  );
}

function MobileLink({ item, pathname }: { item: NavItem; pathname: string }) {
  const active = isActive(pathname, item.href);
  return (
    <Link
      href={item.href}
      aria-current={active ? "page" : undefined}
      className={`relative flex flex-col items-center gap-1 pt-3 pb-2.5 text-xs font-medium ${
        active ? "text-ink" : "text-muted"
      }`}
    >
      {active && (
        <span aria-hidden="true" className="bg-accent absolute top-0 h-[3px] w-8 rounded-b-full" />
      )}
      <span className="relative">
        <item.Icon className="size-5" />
        {/* O imposto fica dentro de "Mais" no celular: o selo de DARF aparece aqui. */}
        {item.href === "/mais" && (
          <span className="absolute -top-1.5 left-3.5">
            <DarfMenuBadge />
          </span>
        )}
      </span>
      {item.label}
    </Link>
  );
}

/** Botão central do celular: atalhos para adicionar (lançamento, provento, arquivo). */
/**
 * "Adicionar": o botão redondo do meio da barra do celular (`fab`) ou o botão do
 * cabeçalho no computador (`header`, só a partir de `lg`), com a mesma lista de ações.
 */
function AddButton({ variant = "fab" }: { variant?: "fab" | "header" }) {
  const [open, setOpen] = useState(false);
  return (
    <div
      className={
        variant === "fab" ? "flex items-center justify-center" : "hidden items-center lg:flex"
      }
    >
      {variant === "fab" ? (
        <button
          type="button"
          onClick={() => setOpen(true)}
          aria-label="Adicionar"
          className="bg-accent text-on-accent focus-visible:outline-brand ring-bg -mt-5 grid size-13 place-items-center rounded-full shadow-lg ring-4 focus-visible:outline-2 focus-visible:outline-offset-2"
        >
          <PlusIcon className="size-6" />
        </button>
      ) : (
        <button
          type="button"
          onClick={() => setOpen(true)}
          className="bg-accent text-on-accent focus-visible:outline-brand flex items-center gap-2 rounded-full px-4 py-2 text-sm font-semibold focus-visible:outline-2 focus-visible:outline-offset-2"
        >
          <PlusIcon className="size-4" />
          Adicionar
        </button>
      )}
      <Modal open={open} onClose={() => setOpen(false)} title="Adicionar">
        <ul className="divide-line -mx-1 flex flex-col divide-y">
          {ADD_ACTIONS.map((action) => (
            <li key={action.href}>
              <Link
                href={action.href}
                onClick={() => setOpen(false)}
                className="hover:bg-mist flex flex-col rounded-xl px-1 py-3.5"
              >
                <span className="font-semibold">{action.label}</span>
                <span className="text-muted text-sm">{action.hint}</span>
              </Link>
            </li>
          ))}
        </ul>
      </Modal>
    </div>
  );
}
