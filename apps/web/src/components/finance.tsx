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
  const gain = onPanel ? "text-gain-on-panel" : "text-gain";
  const loss = onPanel ? "text-loss-on-panel" : "text-loss";
  const tone = hidden ? "" : negative ? loss : gain;
  return (
    <span className={`font-semibold tabular-nums ${tone} ${className}`}>
      {!hidden && <span aria-hidden="true">{negative ? "▼ " : "▲ "}</span>}
      {formatMoney(amount, currency, hidden)}
      {!hidden && (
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
        Por onde você quer começar?
      </h1>
      <p className="text-on-panel-muted mt-4 max-w-prose">
        Para investimentos, importe o extrato de Movimentação da B3 (compras, vendas, eventos,
        proventos e renda fixa) ou o modelo CSV; renda fixa, saldo em conta e cripto você cadastra à
        mão. Para o dinheiro do dia a dia, use Finanças.
      </p>
      <div className="mt-8 flex flex-wrap gap-3">
        <Link
          href="/importar"
          className="bg-accent text-on-accent focus-visible:outline-accent inline-flex items-center gap-2 rounded-full px-5 py-3 font-semibold focus-visible:outline-2 focus-visible:outline-offset-2"
        >
          <ImportIcon className="size-4" />
          Importar investimentos
        </Link>
        <Link
          href="/renda-fixa?novo=1"
          className="border-panel-line text-on-panel hover:bg-panel-line/40 focus-visible:outline-accent inline-flex items-center rounded-full border px-5 py-3 font-semibold focus-visible:outline-2 focus-visible:outline-offset-2"
        >
          Cadastrar renda fixa ou conta
        </Link>
        <Link
          href="/financas"
          className="border-panel-line text-on-panel hover:bg-panel-line/40 focus-visible:outline-accent inline-flex items-center rounded-full border px-5 py-3 font-semibold focus-visible:outline-2 focus-visible:outline-offset-2"
        >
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

export const CURRENCY_NAME: Record<CurrencyCode, string> = {
  BRL: "em reais",
  USD: "em dólares",
};
