"use client";

import { useRef, useState } from "react";

import { MoneyInput, PriceInput, QuantityInput } from "@/components/number-input";
import * as api from "@/lib/api";
import type { CurrencySummary, Position, SaleSimulation } from "@/lib/api";
import type { CurrencyCode } from "@/lib/format";
import { formatMoney, formatQuantity, formatShare } from "@/lib/format";
import { saleInput, saleTaxNotes, weightAfterSale } from "@/lib/sale";

import { useStockExemption } from "./darf-attention";
import { SignedMoney } from "./finance";
import { usePortfolio } from "./portfolio-provider";
import { toField } from "./trade-form";
import { BTN_PRIMARY, FIELD, KPI_2, KPI_LABEL, LABEL, NOTICE } from "./ui";

/** Ativos em ordem de código; os da moeda em uso na tela primeiro. */
function ordered(positions: Position[], currency: CurrencyCode): Position[] {
  return [...positions].sort(
    (a, b) =>
      Number(b.currency === currency) - Number(a.currency === currency) ||
      a.ticker.localeCompare(b.ticker),
  );
}

const startFields = (position: Position) => ({
  quantity: toField(position.quantity),
  price: position.market_price ? toField(position.market_price) : "",
  fees: "",
});

/**
 * "E se eu vender?": resultado, imposto e novo peso de uma venda com a data de hoje. Só
 * simula (a API não grava nada). Começa com a posição inteira pela cotação de agora.
 */
export function SaleSimulator({
  positions,
  summary,
  currency,
  hidden,
}: {
  positions: Position[];
  /** Totais por moeda: o peso é sobre a carteira inteira, com a renda fixa. */
  summary: CurrencySummary[];
  currency: CurrencyCode;
  hidden: boolean;
}) {
  const options = ordered(positions, currency);
  const [ticker, setTicker] = useState(options[0].ticker);
  const position = options.find((item) => item.ticker === ticker) ?? options[0];
  const [fields, setFields] = useState(() => startFields(position));
  const [result, setResult] = useState<SaleSimulation | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const exemption = useStockExemption();
  const { activePortfolio } = usePortfolio();
  // Mudou um campo com um pedido no ar: a resposta antiga não vale mais.
  const latest = useRef(0);

  if (hidden) {
    return (
      <p className="text-muted text-sm">
        Escondido junto com os valores. Toque no olho no topo (&quot;Mostrar valores&quot;) para
        simular.
      </p>
    );
  }

  function change(next: Partial<typeof fields>) {
    latest.current += 1;
    setBusy(false);
    setFields((current) => ({ ...current, ...next }));
    setResult(null);
    setError(null);
  }

  async function simulate(event: React.FormEvent) {
    event.preventDefault();
    const input = saleInput(fields, position);
    if (typeof input === "string") {
      setResult(null);
      setError(input);
      return;
    }
    const mine = (latest.current += 1);
    setBusy(true);
    setError(null);
    try {
      const simulated = await api.simulateSale(input);
      if (mine === latest.current) setResult(simulated);
    } catch (err) {
      if (mine !== latest.current) return;
      setResult(null);
      setError(err instanceof Error ? err.message : "Não foi possível simular.");
    } finally {
      if (mine === latest.current) setBusy(false);
    }
  }

  // A isenção é só de ações em reais, e o imposto do app só da carteira principal.
  const room =
    position.asset_class === "acoes" && position.currency === "BRL" && activePortfolio?.is_main
      ? exemption
      : null;
  const symbol = position.currency === "BRL" ? "R$" : "US$";
  return (
    <div className="flex flex-col gap-5">
      <p className="text-muted text-sm">
        Veja quanto sobra antes de decidir. Nada é lançado nem salvo.
      </p>
      {room && (
        <p className="text-sm">
          {room.exceeded
            ? "As vendas de ações deste mês já passaram do limite de isenção."
            : `Ainda cabem ${formatMoney(room.remaining, "BRL")} em vendas de ações com o lucro isento neste mês.`}
        </p>
      )}
      <form onSubmit={simulate} className="grid gap-4 sm:grid-cols-2" noValidate>
        {options.length > 1 && (
          <label className={LABEL}>
            Ativo
            <select
              value={position.ticker}
              onChange={(event) => {
                const chosen = options.find((item) => item.ticker === event.target.value)!;
                setTicker(chosen.ticker);
                change(startFields(chosen));
              }}
              className={FIELD}
            >
              {options.map((item) => (
                <option key={item.ticker} value={item.ticker}>
                  {item.ticker}
                </option>
              ))}
            </select>
          </label>
        )}
        <label className={LABEL}>
          Quantidade
          <QuantityInput
            value={fields.quantity}
            onChange={(event) => change({ quantity: event.target.value })}
            aria-describedby={error ? "venda-erro" : undefined}
            className={FIELD}
          />
        </label>
        <label className={LABEL}>
          Preço por unidade ({symbol})
          <PriceInput
            value={fields.price}
            onChange={(event) => change({ price: event.target.value })}
            placeholder="0,00"
            aria-describedby={error ? "venda-erro" : undefined}
            className={FIELD}
          />
        </label>
        <label className={LABEL}>
          Custos da venda ({symbol}, opcional)
          <MoneyInput
            value={fields.fees}
            onChange={(event) => change({ fees: event.target.value })}
            placeholder="0,00"
            aria-describedby={error ? "venda-erro" : undefined}
            className={FIELD}
          />
        </label>
        <button type="submit" disabled={busy} className={`${BTN_PRIMARY} sm:col-span-2`}>
          {busy ? "Calculando…" : "Simular venda"}
        </button>
      </form>
      {error && (
        <p id="venda-erro" role="alert" className="text-loss text-sm">
          {error}
        </p>
      )}
      <div role="status">
        {result && (
          <SaleResult
            sale={result}
            position={position}
            total={summary.find((item) => item.currency === position.currency)?.net_worth ?? "0.00"}
          />
        )}
      </div>
    </div>
  );
}

/** O que a venda deixa: resultado, imposto, quanto sobra e o novo peso. */
export function SaleResult({
  sale,
  position,
  total,
}: {
  sale: SaleSimulation;
  position: Position;
  total: string;
}) {
  const { currency, tax } = sale;
  const weight = weightAfterSale(position, sale.quantity_left, total);
  const notes = saleTaxNotes(sale);
  return (
    <div className="flex flex-col gap-4">
      <dl className="bg-mist/60 grid grid-cols-2 gap-4 rounded-2xl p-4">
        <div>
          <dt className={KPI_LABEL}>{sale.profit.startsWith("-") ? "Prejuízo" : "Lucro"}</dt>
          <dd className={KPI_2}>
            <SignedMoney amount={sale.profit} currency={currency} hidden={false} />
          </dd>
        </div>
        <div>
          <dt className={KPI_LABEL}>
            {tax?.extra_tax.startsWith("-") ? "Imposto a menos no mês" : "Imposto a mais no mês"}
          </dt>
          <dd className={KPI_2}>
            {tax ? (
              formatMoney(tax.extra_tax.replace("-", ""), "BRL")
            ) : (
              <span className="text-muted text-base">não calculado</span>
            )}
          </dd>
        </div>
        <div>
          <dt className={KPI_LABEL}>
            {!tax
              ? "Você recebe"
              : tax.partial
                ? "Sobra, com imposto parcial"
                : "Sobra depois do imposto"}
          </dt>
          <dd className="text-lg font-semibold tabular-nums">
            {formatMoney(tax?.net_after_tax ?? sale.proceeds, currency)}
          </dd>
        </div>
        <div>
          <dt className={KPI_LABEL}>Peso na carteira</dt>
          <dd className="text-lg font-semibold tabular-nums">
            {formatShare(position.weight_pct)} para {formatShare(weight ?? "0.00")}
          </dd>
        </div>
      </dl>
      {notes.length > 0 && (
        <ul className={`${NOTICE} flex flex-col gap-2`}>
          {notes.map((note) => (
            <li key={note}>{note}</li>
          ))}
        </ul>
      )}
      <p className="text-muted text-xs">
        {sale.quantity_left === "0"
          ? `Você zera a posição em ${sale.ticker}.`
          : `Sobram ${formatQuantity(sale.quantity_left)} de ${sale.ticker}.`}{" "}
        Custo do que sai{sale.day_trade ? "" : ", pelo preço médio"}:{" "}
        {formatMoney(sale.cost_basis, currency)}. O peso supõe que o dinheiro saia da carteira.{" "}
        {sale.disclaimer}
      </p>
    </div>
  );
}
