import Link from "next/link";
import type { ReactNode } from "react";

import type { CurrencyCode } from "@/lib/format";
import { formatMoney, formatPercent, isNegative } from "@/lib/format";

import { ImportIcon } from "./icons";
import { BTN_ACCENT, BTN_PANEL, BTN_SECONDARY, CARD } from "./ui";

/** Zero não é ganho nem perda: fica sem cor e sem seta. */
const ZERO = /^-?0+(\.0+)?$/;

/** Ganho/perda: cor + seta + texto para leitor de tela (nunca só cor). */
export function SignedMoney({
  amount,
  currency,
  hidden,
  className = "",
  onPanel = false,
  gainLabel = "lucro",
  lossLabel = "prejuízo",
}: {
  amount: string;
  currency: CurrencyCode;
  hidden: boolean;
  className?: string;
  /** O que o leitor de tela ouve depois do valor (ex.: "sobrou" / "faltou"). */
  gainLabel?: string;
  lossLabel?: string;
  /** Sobre o painel verde do patrimônio: tons claros com contraste AA. */
  onPanel?: boolean;
}) {
  const negative = isNegative(amount);
  const zero = ZERO.test(amount);
  const gain = onPanel ? "text-gain-on-panel" : "text-gain";
  const loss = onPanel ? "text-loss-on-panel" : "text-loss";
  const tone = hidden || zero ? "" : negative ? loss : gain;
  return (
    <span className={`font-semibold whitespace-nowrap tabular-nums ${tone} ${className}`}>
      {!hidden && !zero && <span aria-hidden="true">{negative ? "▼ " : "▲ "}</span>}
      {formatMoney(amount, currency, hidden)}
      {!hidden && !zero && (
        <span className="sr-only">{negative ? ` (${lossLabel})` : ` (${gainLabel})`}</span>
      )}
    </span>
  );
}

export function SignedPercent({
  value,
  suffix,
  hidden = false,
}: {
  value: string;
  suffix?: string;
  hidden?: boolean;
}) {
  const negative = isNegative(value);
  const zero = ZERO.test(value);
  return (
    <span className={`tabular-nums ${hidden || zero ? "" : negative ? "text-loss" : "text-gain"}`}>
      {formatPercent(value, hidden)}
      {suffix ? ` ${suffix}` : ""}
    </span>
  );
}

/** O convite de uma tela que ainda não tem o que mostrar: o que vai aparecer nela e como. */
export function EmptyScreen({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section aria-labelledby="tela-vazia" className={`${CARD} items-start`}>
      <h2 id="tela-vazia" className="font-display text-xl font-semibold">
        {title}
      </h2>
      <p className="text-muted max-w-prose">{children}</p>
      <div className="flex flex-wrap gap-3">
        <Link href="/importar" className={`${BTN_ACCENT} focus-visible:outline-brand!`}>
          <ImportIcon className="size-4" />
          Importar da B3
        </Link>
        <Link href="/lancamentos" className={BTN_SECONDARY}>
          Lançar uma compra
        </Link>
      </div>
    </section>
  );
}

export function EmptyPortfolio() {
  return (
    <section className="bg-panel text-on-panel rounded-[28px] px-6 py-12 sm:px-12 sm:py-16">
      <h1 className="font-display max-w-xl text-3xl font-semibold sm:text-4xl">
        Por onde você quer começar?
      </h1>
      <p className="text-on-panel-muted mt-4 max-w-prose">
        Para investimentos, importe o extrato de Movimentação da B3 (compras, vendas, eventos,
        proventos e renda fixa) ou o modelo CSV; renda fixa, saldo em conta e cripto você cadastra à
        mão. Para o dinheiro do dia a dia, use Finanças.
      </p>
      <div className="mt-8 flex flex-wrap gap-3">
        <Link href="/importar" className={BTN_ACCENT}>
          <ImportIcon className="size-4" />
          Importar investimentos
        </Link>
        <Link href="/renda-fixa?novo=1" className={BTN_PANEL}>
          Cadastrar renda fixa ou conta
        </Link>
        <Link href="/financas" className={BTN_PANEL}>
          Anotar gastos do dia a dia
        </Link>
      </div>
      <p className="text-on-panel-muted mt-5 text-sm">
        Alguém compartilhou uma carteira com você?{" "}
        <Link href="/familia" className="text-on-panel font-medium underline underline-offset-4">
          Ver em Família
        </Link>
      </p>
    </section>
  );
}

/**
 * Convite curto para quem já usa Finanças e ainda não tem investimentos: fica depois dos
 * números do dia a dia, em vez do convite grande no topo (`EmptyPortfolio`).
 */
export function InvestInvite() {
  return (
    <section aria-labelledby="invest-invite" className={CARD}>
      <h2 id="invest-invite" className="font-display text-lg font-semibold">
        Quer acompanhar seus investimentos também?
      </h2>
      <p className="text-muted max-w-prose text-sm">
        Importe o extrato de Movimentação da B3 ou cadastre renda fixa à mão. Eles entram no seu
        patrimônio aqui na Visão geral.
      </p>
      <div className="flex flex-wrap gap-3">
        <Link href="/importar" className={`${BTN_ACCENT} focus-visible:outline-brand!`}>
          <ImportIcon className="size-4" />
          Importar investimentos
        </Link>
        <Link href="/renda-fixa?novo=1" className={BTN_SECONDARY}>
          Cadastrar renda fixa
        </Link>
      </div>
    </section>
  );
}

export const CURRENCY_NAME: Record<CurrencyCode, string> = {
  BRL: "em reais",
  USD: "em dólares",
};
