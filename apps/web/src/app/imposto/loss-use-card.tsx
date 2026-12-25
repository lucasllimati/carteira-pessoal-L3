"use client";

import Link from "next/link";
import { useState } from "react";

import { usePortfolio } from "@/components/portfolio-provider";
import { BTN_SECONDARY, CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import * as api from "@/lib/api";
import type { LossUseItem } from "@/lib/api";
import { toCents } from "@/lib/decimal";
import { formatMoney } from "@/lib/format";

/** O máximo de cotações por pedido (o mesmo da API). */
const MAX_PRICES = 60;
const GROUP: Record<string, string> = {
  comum: "ações, ETFs e BDRs",
  fii: "FIIs",
  day_trade: "day trade",
};

/** As posições em reais abaixo do preço médio, da maior perda para a menor. */
export function losingPrices(positions: api.Position[]) {
  const cents = (item: api.Position) => toCents(item.unrealized_profit ?? "0");
  return positions
    .filter((item) => item.currency === "BRL" && item.market_price !== null)
    .filter((item) => cents(item) < BigInt(0))
    .sort((a, b) => (cents(a) < cents(b) ? -1 : 1))
    .slice(0, MAX_PRICES)
    .map((item) => ({ ticker: item.ticker, unit_price: item.market_price as string }));
}

/** "Prejuízo que pode ser usado" (ideia A3): só calcula quando a pessoa pede. */
export function LossUseCard() {
  const { data, quotes, hidden, activePortfolio } = usePortfolio();
  const [result, setResult] = useState<Awaited<ReturnType<typeof api.getLossUse>> | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  // O imposto do app é só da carteira principal; as cotações são da carteira em uso.
  if (!data || !activePortfolio?.is_main || data.positions.length === 0) return null;
  const prices = losingPrices(data.positions);

  async function simulate() {
    setBusy(true);
    setMessage(null);
    try {
      setResult(await api.getLossUse(prices));
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Não deu certo.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-labelledby="prejuizo-usar" className={CARD}>
      <div>
        <h2 id="prejuizo-usar" className={CARD_TITLE}>
          Prejuízo que pode ser usado
        </h2>
        <p className={SUBTITLE}>
          O que cada posição no negativo faria no imposto deste mês, se fosse vendida hoje.
        </p>
      </div>
      {!quotes ? (
        <p className="text-sm">
          Precisa das cotações.{" "}
          <Link href="/carteira" className="text-brand font-medium underline underline-offset-4">
            Ligue em Posições
          </Link>
          .
        </p>
      ) : prices.length === 0 ? (
        <p className="text-sm">Nenhuma posição em reais está abaixo do preço médio.</p>
      ) : (
        <button
          type="button"
          disabled={busy}
          onClick={() => void simulate()}
          className={`${BTN_SECONDARY} self-start`}
        >
          {busy ? "Calculando…" : result ? "Atualizar" : "Calcular"}
        </button>
      )}
      <p role="alert" className="text-loss text-sm empty:hidden">
        {message ?? ""}
      </p>
      <div aria-live="polite">
        {result && (
          <LossUseList items={result.items} disclaimer={result.disclaimer} hidden={hidden} />
        )}
      </div>
    </section>
  );
}

export function LossUseList({
  items,
  disclaimer,
  hidden,
}: {
  items: LossUseItem[];
  disclaimer: string;
  hidden: boolean;
}) {
  const money = (value: string) => formatMoney(value.replace("-", ""), "BRL", hidden);
  if (items.length === 0) {
    return <p className="text-sm">Nenhuma dessas posições entra no imposto mensal.</p>;
  }
  return (
    <div className="flex flex-col gap-3">
      <ul className="divide-line divide-y text-sm">
        {items.map((item) => (
          <li key={item.ticker} className="flex flex-col gap-0.5 py-2.5">
            <p className="flex flex-wrap items-baseline justify-between gap-x-4">
              <span className="font-semibold">{item.ticker}</span>
              <span className="tabular-nums">prejuízo de {money(item.loss)}</span>
            </p>
            {effects(item, money).map((line) => (
              <p key={line} className="text-muted">
                {line}
              </p>
            ))}
          </li>
        ))}
      </ul>
      <p className="text-muted text-xs">
        Cada linha vale sozinha: vender mais de uma muda a conta, porque o limite de isenção soma as
        vendas do mês. Sem os custos da venda. Não é recomendação de venda. {disclaimer}
      </p>
    </div>
  );
}

/** O efeito da venda em frases; o aumento do imposto vem antes de tudo. */
function effects(item: LossUseItem, money: (value: string) => string): string[] {
  const { tax } = item;
  const extra = toCents(tax.extra_tax);
  const lines: string[] = [];
  if (extra > BigInt(0)) {
    lines.push(
      `O imposto do mês sobe ${money(tax.extra_tax)}${tax.loses_exemption ? ": as vendas passam do limite, e o lucro que era isento passa a pagar" : ""}.`,
    );
  } else if (extra < BigInt(0)) {
    lines.push(`O imposto do mês cai ${money(tax.extra_tax)}.`);
  }
  for (const { pool, change } of tax.loss_changes) {
    if (toCents(change) > BigInt(0)) {
      lines.push(`Ficam ${money(change)} para abater de lucros futuros de ${GROUP[pool]}.`);
    }
  }
  if (lines.length === 0) lines.push("Não muda o imposto do mês.");
  if (item.cost_pending) lines.push("O preço médio está incompleto: o prejuízo pode ser outro.");
  if (tax.uncertain && !item.cost_pending) {
    lines.push("O imposto pode mudar: há outra venda com o custo incompleto.");
  }
  if (tax.estimated) lines.push("Estimativa: há lançamento com a data da liquidação.");
  return lines;
}
