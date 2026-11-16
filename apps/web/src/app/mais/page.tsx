import type { Metadata } from "next";
import Link from "next/link";

import { AccountIcon, BudgetIcon, IncomeIcon, TaxIcon } from "@/components/icons";
import { SignOutButton } from "@/components/sign-out-button";

// Só aparece com sessão (a moldura mostra login/indisponível no lugar): validação de
// navegação instantânea do Next não se aplica a páginas protegidas por login.
export const instant = false;

export const metadata: Metadata = { title: "Mais" };

const SOON = [
  { href: "/proventos", label: "Proventos", Icon: IncomeIcon },
  { href: "/imposto", label: "Imposto de renda", Icon: TaxIcon },
  { href: "/financas", label: "Finanças", Icon: BudgetIcon },
];

const LIST = "bg-surface divide-line flex flex-col divide-y overflow-hidden rounded-2xl";
const ROW =
  "hover:bg-mist focus-visible:outline-brand flex w-full items-center gap-3 px-4 py-4 focus-visible:outline-2 focus-visible:-outline-offset-2";

/** Menu do celular: conta e as seções que não cabem na barra inferior. */
export default function MaisPage() {
  return (
    <nav aria-label="Outras seções" className="flex flex-col gap-6">
      <h1 className="sr-only">Mais</h1>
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
            <SignOutButton className={ROW} />
          </li>
        </ul>
      </section>
      <section aria-labelledby="mais-breve" className="flex flex-col gap-2">
        <h2 id="mais-breve" className="text-muted px-1 text-sm">
          Em breve
        </h2>
        <ul className={LIST}>
          {SOON.map(({ href, label, Icon }) => (
            <li key={href}>
              <Link href={href} className={`${ROW} text-muted`}>
                <Icon className="size-5" />
                <span className="flex-1 font-medium">{label}</span>
              </Link>
            </li>
          ))}
        </ul>
      </section>
    </nav>
  );
}
