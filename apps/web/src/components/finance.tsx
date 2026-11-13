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
}: {
  amount: string;
  currency: CurrencyCode;
  hidden: boolean;
  className?: string;
}) {
  const negative = isNegative(amount);
  const tone = hidden ? "" : negative ? "text-loss" : "text-gain";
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
    <section className="border-line bg-surface rounded-2xl border border-dashed px-6 py-12 text-center sm:px-12">
      <h1 className="text-2xl font-semibold tracking-tight">Sua carteira ainda está vazia</h1>
      <p className="text-muted mx-auto mt-3 max-w-prose">
        Importe o Excel de Negociação da B3 ou o modelo CSV para ver patrimônio, preço médio,
        rentabilidade e o resultado das vendas.
      </p>
      <Link
        href="/importar"
        className="bg-petrol text-on-petrol hover:bg-petrol-strong focus-visible:outline-petrol mt-6 inline-flex items-center gap-2 rounded-lg px-5 py-2.5 font-medium focus-visible:outline-2 focus-visible:outline-offset-2"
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
