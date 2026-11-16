import type { Metadata } from "next";
import Link from "next/link";

import { AccountIcon, BudgetIcon, IncomeIcon, TaxIcon } from "@/components/icons";

// Só aparece com sessão (a moldura mostra login/indisponível no lugar): validação de
// navegação instantânea do Next não se aplica a páginas protegidas por login.
export const instant = false;

export const metadata: Metadata = { title: "Mais" };

const ITEMS = [
  { href: "/proventos", label: "Proventos", Icon: IncomeIcon, soon: true },
  { href: "/imposto", label: "Imposto de renda", Icon: TaxIcon, soon: true },
  { href: "/financas", label: "Finanças", Icon: BudgetIcon, soon: true },
  { href: "/conta", label: "Conta e privacidade", Icon: AccountIcon, soon: false },
];

/** Menu do celular para as seções que não cabem na barra inferior. */
export default function MaisPage() {
  return (
    <nav aria-label="Outras seções">
      <ul className="divide-line border-line bg-surface flex flex-col divide-y overflow-hidden rounded-xl border">
        {ITEMS.map(({ href, label, Icon, soon }) => (
          <li key={href}>
            <Link href={href} className="hover:bg-mist flex items-center gap-3 px-4 py-4">
              <Icon className="text-petrol size-5" />
              <span className="flex-1 font-medium">{label}</span>
              {soon && <span className="text-muted text-xs">em breve</span>}
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}
