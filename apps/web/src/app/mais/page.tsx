import type { Metadata } from "next";
import Link from "next/link";

import {
  AccountIcon,
  AnalysisIcon,
  BudgetIcon,
  CalendarIcon,
  EntriesIcon,
  FamilyIcon,
  FlagIcon,
  FixedIncomeIcon,
  ImportIcon,
  IncomeIcon,
  LendIcon,
  MonthCloseIcon,
  ReserveIcon,
  TargetIcon,
  TaxIcon,
  WalletIcon,
} from "@/components/icons";
import { BudgetMenuBadge } from "@/components/budget-attention";
import { DarfMenuBadge } from "@/components/darf-attention";
import { SignOutButton } from "@/components/sign-out-button";
import { ThemeCycleButton } from "@/components/theme-picker";

// Só aparece com sessão (a moldura mostra login/indisponível no lugar): validação de
// navegação instantânea do Next não se aplica a páginas protegidas por login.
export const instant = false;

export const metadata: Metadata = { title: "Mais" };

const PORTFOLIO = [
  { href: "/proventos", label: "Proventos", Icon: IncomeIcon },
  { href: "/analise", label: "Análise e oportunidades", Icon: AnalysisIcon },
  { href: "/metas", label: "Metas e número mágico", Icon: TargetIcon },
  { href: "/aluguel", label: "Aluguel de ações", Icon: LendIcon },
  { href: "/imposto", label: "Imposto de renda", Icon: TaxIcon },
  { href: "/renda-fixa", label: "Renda fixa e outros", Icon: FixedIncomeIcon },
  { href: "/reserva", label: "Reserva de emergência", Icon: ReserveIcon },
  { href: "/lancamentos", label: "Compras e vendas", Icon: EntriesIcon },
  { href: "/importar", label: "Importar investimentos", Icon: ImportIcon },
  { href: "/carteiras", label: "Carteiras", Icon: WalletIcon },
  { href: "/familia", label: "Família: compartilhar carteira", Icon: FamilyIcon },
];

const DAILY = [
  { href: "/financas", label: "Finanças: contas, cartões e gastos", Icon: BudgetIcon },
  { href: "/agenda", label: "Agenda: vencimentos e proventos", Icon: CalendarIcon },
  { href: "/objetivos", label: "Objetivos com nome e prazo", Icon: FlagIcon },
  { href: "/fechamento", label: "Fechamento do mês", Icon: MonthCloseIcon },
];

const LIST = "bg-surface divide-line flex flex-col divide-y overflow-hidden rounded-2xl";
const ROW =
  "hover:bg-mist focus-visible:outline-brand flex w-full items-center gap-3 px-4 py-4 focus-visible:outline-2 focus-visible:-outline-offset-2";

/** Menu do celular: conta e as seções que não cabem na barra inferior. */
export default function MaisPage() {
  return (
    <nav aria-label="Outras seções" className="flex flex-col gap-6">
      <h1 className="sr-only">Mais</h1>
      <section aria-labelledby="mais-dia" className="flex flex-col gap-2">
        <h2 id="mais-dia" className="text-muted px-1 text-sm">
          Dia a dia
        </h2>
        <ul className={LIST}>
          {DAILY.map(({ href, label, Icon }) => (
            <li key={href}>
              <Link href={href} className={ROW}>
                <Icon className="text-muted size-5" />
                <span className="flex-1 font-medium">{label}</span>
                {href === "/financas" && <BudgetMenuBadge />}
              </Link>
            </li>
          ))}
        </ul>
      </section>
      <section aria-labelledby="mais-carteira" className="flex flex-col gap-2">
        <h2 id="mais-carteira" className="text-muted px-1 text-sm">
          Carteira
        </h2>
        <ul className={LIST}>
          {PORTFOLIO.map(({ href, label, Icon }) => (
            <li key={href}>
              <Link href={href} className={ROW}>
                <Icon className="text-muted size-5" />
                <span className="flex-1 font-medium">{label}</span>
                {href === "/imposto" && <DarfMenuBadge />}
              </Link>
            </li>
          ))}
        </ul>
      </section>
      <section aria-labelledby="mais-conta" className="flex flex-col gap-2">
        <h2 id="mais-conta" className="text-muted px-1 text-sm">
          Sua conta
        </h2>
        <ul className={LIST}>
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
