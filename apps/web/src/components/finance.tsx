import Link from "next/link";

import type { CurrencyCode } from "@/lib/format";
import { formatMoney, formatPercent, isNegative } from "@/lib/format";

import { ImportIcon } from "./icons";

/** Ganho/perda: cor + seta + texto para leitor de tela (nunca só cor). */
export function SignedMoney({
  amount,
  currency,
  hidden,
  className = "",
  onPanel = false,
}: {
  amount: string;
  currency: CurrencyCode;
  hidden: boolean;
  className?: string;
  /** Sobre o painel verde do patrimônio: tons claros com contraste AA. */
  onPanel?: boolean;
}) {
  const negative = isNegative(amount);
  const gain = onPanel ? "text-gain-on-panel" : "text-gain";
  const loss = onPanel ? "text-loss-on-panel" : "text-loss";
  const tone = hidden ? "" : negative ? loss : gain;
  return (
    <span className={`font-semibold tabular-nums ${tone} ${className}`}>
      {!hidden && <span aria-hidden="true">{negative ? "▼ " : "▲ "}</span>}
      {formatMoney(amount, currency, hidden)}
      {!hidden && <span className="sr-only">{negative ? " (prejuízo)" : " (lucro)"}</span>}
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
  return (
    <span className={`tabular-nums ${hidden ? "" : negative ? "text-loss" : "text-gain"}`}>
      {formatPercent(value, hidden)}
      {suffix ? ` ${suffix}` : ""}
    </span>
  );
}

export function EmptyPortfolio() {
  return (
    <section className="bg-panel text-on-panel rounded-[28px] px-6 py-12 sm:px-12 sm:py-16">
      <h1 className="font-display max-w-xl text-3xl font-semibold sm:text-4xl">
        Sua carteira começa com o primeiro arquivo
      </h1>
      <p className="text-on-panel-muted mt-4 max-w-prose">
        Importe o Excel de Negociação da B3 ou o modelo CSV. Em seguida aparecem patrimônio, preço
        médio, rentabilidade e o resultado de cada venda.
      </p>
      <Link
        href="/importar"
        className="bg-accent text-on-accent focus-visible:outline-accent mt-8 inline-flex items-center gap-2 rounded-full px-5 py-3 font-semibold focus-visible:outline-2 focus-visible:outline-offset-2"
      >
        <ImportIcon className="size-4" />
        Importar lançamentos
      </Link>
    </section>
  );
}

export const CURRENCY_NAME: Record<CurrencyCode, string> = {
  BRL: "em reais",
  USD: "em dólares",
};
