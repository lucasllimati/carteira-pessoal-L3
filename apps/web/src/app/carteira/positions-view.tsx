"use client";

import Link from "next/link";
import { useState } from "react";

import { ClassAllocation } from "@/components/class-allocation";
import { EmptyPortfolio, SignedMoney, SignedPercent } from "@/components/finance";
import { usePortfolio } from "@/components/portfolio-provider";
import { PortfolioUnavailable } from "@/components/service-status";
import * as api from "@/lib/api";
import type { AssetClass, ClassSlice, Position, Sale } from "@/lib/api";
import { CLASS_LABEL, CLASSES_BY_CURRENCY } from "@/lib/classes";
import type { CurrencyCode } from "@/lib/format";
import { formatDate, formatMoney, formatPercent, formatQuantity } from "@/lib/format";

const SECTION_TITLE: Record<CurrencyCode, string> = { BRL: "No Brasil", USD: "No exterior" };

export function PositionsView() {
  const { data, hidden, offline } = usePortfolio();
  if (!data && offline) return <PortfolioUnavailable />;
  if (!data || (data.positions.length === 0 && data.realized.length === 0)) {
    return <EmptyPortfolio />;
  }

  return (
    <div className="flex flex-col gap-10">
      <h1 className="sr-only">Posições</h1>
      <ClassAllocation slices={data.classes} hidden={hidden} />
      {data.positions.some((p) => p.cost_pending) && (
        <p className="bg-warn-bg text-warn-ink rounded-2xl p-4 text-sm">
          Há bonificação ou subscrição sem custo informado: o preço médio dos ativos marcados está
          menor do que o real.{" "}
          <Link href="/lancamentos#eventos" className="font-semibold underline underline-offset-4">
            Informar em Lançamentos
          </Link>
        </p>
      )}
      {data.holdings.some((h) => !h.is_emergency_reserve && !h.closed) && (
        <Link
          href="/renda-fixa"
          className="bg-surface hover:bg-mist/60 focus-visible:outline-brand flex flex-wrap items-center justify-between gap-3 rounded-2xl p-4 text-sm focus-visible:outline-2"
        >
          <span>
            <span className="font-semibold">Renda fixa e outros</span>
            <span className="text-muted">
              {" "}
              · {data.holdings.filter((h) => !h.is_emergency_reserve && !h.closed).length}{" "}
              investimento(s) acompanhados pelo valor
            </span>
          </span>
          <span className="text-brand font-semibold">Ver</span>
        </Link>
      )}
      {data.summary
        .filter(({ currency }) => data.positions.some((p) => p.currency === currency))
        .map(({ currency }) => (
          <CurrencySection
            key={currency}
            currency={currency}
            positions={data.positions.filter((p) => p.currency === currency)}
            slices={data.classes.filter((c) => c.currency === currency)}
            showMarket={data.quotes_requested}
            hidden={hidden}
          />
        ))}
      <SalesSection sales={data.realized} hidden={hidden} />
      <p className="text-muted max-w-prose text-xs">
        Preço médio inclui os custos informados. Resultado não realizado considera só a cotação, sem
        proventos. A classe de cada ativo é sugerida pelo código; troque se não estiver certa.
        Valores de apoio: confira com um contador antes de declarar.
      </p>
    </div>
  );
}

const th = "px-4 py-3 font-medium whitespace-nowrap";
const td = "px-4 py-3.5 text-right tabular-nums whitespace-nowrap";
const weight = (p: Position) => formatPercent(p.weight_pct).replace("+", "");

function CurrencySection({
  currency,
  positions,
  slices,
  showMarket,
  hidden,
}: {
  currency: CurrencyCode;
  positions: Position[];
  slices: ClassSlice[];
  showMarket: boolean;
  hidden: boolean;
}) {
  if (positions.length === 0) return null;
  const id = `posicoes-${currency}`;
  return (
    <section aria-labelledby={id} className="flex flex-col gap-6">
      <h2 id={id} className="font-display flex items-baseline gap-2 text-2xl font-semibold">
        {SECTION_TITLE[currency]}
        <span className="text-muted font-sans text-sm font-normal">
          {positions.length} {positions.length === 1 ? "ativo" : "ativos"}
        </span>
      </h2>
      {CLASSES_BY_CURRENCY[currency].map((assetClass) => {
        const items = positions.filter((p) => p.asset_class === assetClass);
        if (items.length === 0) return null;
        const slice = slices.find((s) => s.asset_class === assetClass);
        return (
          <ClassGroup
            key={assetClass}
            assetClass={assetClass}
            slice={slice}
            positions={items}
            showMarket={showMarket}
            hidden={hidden}
          />
        );
      })}
    </section>
  );
}

function ClassGroup({
  assetClass,
  slice,
  positions,
  showMarket,
  hidden,
}: {
  assetClass: AssetClass;
  slice: ClassSlice | undefined;
  positions: Position[];
  showMarket: boolean;
  hidden: boolean;
}) {
  const id = `classe-${positions[0]?.currency}-${assetClass}`;
  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 px-1">
        <h3 id={id} className="text-lg font-semibold">
          {CLASS_LABEL[assetClass]}
          <span className="text-muted ml-2 text-sm font-normal">
            {positions.length} {positions.length === 1 ? "ativo" : "ativos"}
          </span>
        </h3>
        {slice && (
          <p className="text-muted text-sm tabular-nums">
            {formatMoney(slice.current_value, slice.currency, hidden)},{" "}
            {formatPercent(slice.weight_pct).replace("+", "")}
            {slice.target_pct !== null &&
              ` (meta ${formatPercent(slice.target_pct).replace("+", "")})`}
          </p>
        )}
      </div>

      {/* Celular: um cartão por ativo, sem rolagem lateral. */}
      <ul aria-labelledby={id} className="flex flex-col gap-2 md:hidden">
        {positions.map((p) => (
          <li key={p.ticker} className="bg-surface rounded-2xl p-4">
            <div className="flex items-baseline justify-between gap-3">
              <span className="flex items-center gap-2 font-semibold">
                {p.ticker}
                {p.cost_pending && <CostPending />}
              </span>
              <span className="font-semibold tabular-nums">
                {formatMoney(p.market_value ?? p.total_cost, p.currency, hidden)}
              </span>
            </div>
            <p className="text-muted mt-1 text-sm tabular-nums">
              {formatQuantity(p.quantity, hidden)} a{" "}
              {formatMoney(p.average_cost, p.currency, hidden)} de preço médio
            </p>
            <div className="mt-3 flex items-center justify-between gap-3 text-sm">
              {showMarket && p.unrealized_profit !== null ? (
                <span className="flex items-baseline gap-2">
                  <SignedMoney amount={p.unrealized_profit} currency={p.currency} hidden={hidden} />
                  {p.unrealized_pct !== null && (
                    <SignedPercent value={p.unrealized_pct} hidden={hidden} />
                  )}
                </span>
              ) : (
                <span className="text-muted">Pelo custo</span>
              )}
              <span className="text-muted tabular-nums">{weight(p)} da carteira</span>
            </div>
            <ClassSelect position={p} className="mt-3 w-full" />
          </li>
        ))}
      </ul>

      <div className="bg-surface hidden overflow-x-auto rounded-2xl md:block">
        <table aria-labelledby={id} className="w-full text-sm">
          <thead className="border-line text-muted border-b text-left">
            <tr>
              <th scope="col" className={th}>
                Ativo
              </th>
              <th scope="col" className={`${th} text-right`}>
                Quantidade
              </th>
              <th scope="col" className={`${th} text-right`}>
                Preço médio
              </th>
              {showMarket && (
                <th scope="col" className={`${th} text-right`}>
                  Cotação
                </th>
              )}
              <th scope="col" className={`${th} text-right`}>
                {showMarket ? "Valor atual" : "Custo"}
              </th>
              {showMarket && (
                <th scope="col" className={`${th} text-right`}>
                  Resultado
                </th>
              )}
              <th scope="col" className={`${th} text-right`}>
                % da carteira
              </th>
              <th scope="col" className={th}>
                Classe
              </th>
            </tr>
          </thead>
          <tbody className="divide-line divide-y">
            {positions.map((p) => (
              <tr key={p.ticker} className="hover:bg-mist/60">
                <th scope="row" className="px-4 py-3.5 text-left font-semibold">
                  <span className="flex items-center gap-2">
                    {p.ticker}
                    {p.cost_pending && <CostPending />}
                  </span>
                </th>
                <td className={td}>{formatQuantity(p.quantity, hidden)}</td>
                <td className={td}>{formatMoney(p.average_cost, p.currency, hidden)}</td>
                {showMarket && (
                  <td className={td}>
                    {p.market_price === null ? (
                      <span className="text-muted">indisponível</span>
                    ) : (
                      <>
                        {formatMoney(p.market_price, p.currency, hidden)}
                        {p.day_change_pct !== null && (
                          <span className="block text-xs">
                            <SignedPercent value={p.day_change_pct} suffix="hoje" />
                          </span>
                        )}
                      </>
                    )}
                  </td>
                )}
                <td className={td}>
                  {formatMoney(p.market_value ?? p.total_cost, p.currency, hidden)}
                </td>
                {showMarket && (
                  <td className={td}>
                    {p.unrealized_profit === null ? (
                      "—"
                    ) : (
                      <>
                        <SignedMoney
                          amount={p.unrealized_profit}
                          currency={p.currency}
                          hidden={hidden}
                        />
                        {p.unrealized_pct !== null && (
                          <span className="block text-xs">
                            <SignedPercent value={p.unrealized_pct} hidden={hidden} />
                          </span>
                        )}
                      </>
                    )}
                  </td>
                )}
                <td className={`${td} text-muted`}>{weight(p)}</td>
                <td className="px-4 py-2.5">
                  <ClassSelect position={p} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

/** Troca a classe do ativo na hora (a API confere se combina com a moeda). */
function ClassSelect({ position, className = "" }: { position: Position; className?: string }) {
  const { refresh } = usePortfolio();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function change(value: AssetClass) {
    setBusy(true);
    setError(null);
    try {
      await api.setAssetClass(position.ticker, value);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não foi possível trocar a classe.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <span className={`flex flex-col gap-1 ${className}`}>
      <select
        aria-label={`Classe de ${position.ticker}`}
        value={position.asset_class}
        disabled={busy}
        onChange={(event) => void change(event.target.value as AssetClass)}
        className="border-line bg-bg focus-visible:outline-brand rounded-full border px-3 py-1.5 text-sm focus-visible:outline-2 disabled:opacity-60"
      >
        {CLASSES_BY_CURRENCY[position.currency].map((assetClass) => (
          <option key={assetClass} value={assetClass}>
            {CLASS_LABEL[assetClass]}
          </option>
        ))}
      </select>
      {error && (
        <span role="alert" className="text-loss text-xs">
          {error}
        </span>
      )}
    </span>
  );
}

function SalesSection({ sales, hidden }: { sales: Sale[]; hidden: boolean }) {
  return (
    <section aria-labelledby="vendas">
      <h2
        id="vendas"
        className="font-display mb-3 flex items-baseline gap-2 text-2xl font-semibold"
      >
        Vendas
        <span className="text-muted font-sans text-sm font-normal">
          {sales.length} {sales.length === 1 ? "venda" : "vendas"}
        </span>
      </h2>
      {sales.length === 0 ? (
        <p className="text-muted text-sm">Nenhuma venda registrada ainda.</p>
      ) : (
        <>
          <ul className="flex flex-col gap-2 md:hidden">
            {sales.map((s, index) => (
              <li
                key={`${s.trade_date}-${s.ticker}-${index}`}
                className="bg-surface rounded-2xl p-4"
              >
                <div className="flex items-baseline justify-between gap-3">
                  <span className="flex items-center gap-2 font-semibold">
                    {s.ticker}
                    {s.cost_pending && <CostPending />}
                  </span>
                  <SignedMoney amount={s.profit} currency={s.currency} hidden={hidden} />
                </div>
                <p className="text-muted mt-1 text-sm tabular-nums">
                  {formatDate(s.trade_date)}: {formatQuantity(s.quantity, hidden)} vendidos por{" "}
                  {formatMoney(s.proceeds, s.currency, hidden)}
                </p>
              </li>
            ))}
          </ul>
          <div className="bg-surface hidden overflow-x-auto rounded-2xl md:block">
            <table className="w-full text-sm">
              <thead className="border-line text-muted border-b text-left">
                <tr>
                  <th scope="col" className={th}>
                    Data
                  </th>
                  <th scope="col" className={th}>
                    Ativo
                  </th>
                  <th scope="col" className={`${th} text-right`}>
                    Quantidade
                  </th>
                  <th scope="col" className={`${th} text-right`}>
                    Valor líquido
                  </th>
                  <th scope="col" className={`${th} text-right`}>
                    Custo
                  </th>
                  <th scope="col" className={`${th} text-right`}>
                    Resultado
                  </th>
                </tr>
              </thead>
              <tbody className="divide-line divide-y">
                {sales.map((s, index) => (
                  <tr key={`${s.trade_date}-${s.ticker}-${index}`} className="hover:bg-mist/60">
                    <td className="px-4 py-3.5 tabular-nums">{formatDate(s.trade_date)}</td>
                    <th scope="row" className="px-4 py-3.5 text-left font-semibold">
                      <span className="flex items-center gap-2">
                        {s.ticker}
                        {s.cost_pending && <CostPending />}
                      </span>
                    </th>
                    <td className={td}>{formatQuantity(s.quantity, hidden)}</td>
                    <td className={td}>{formatMoney(s.proceeds, s.currency, hidden)}</td>
                    <td className={td}>{formatMoney(s.cost_basis, s.currency, hidden)}</td>
                    <td className={td}>
                      <SignedMoney amount={s.profit} currency={s.currency} hidden={hidden} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}

/** Selo de preço médio incompleto (bonificação ou subscrição sem custo informado). */
function CostPending() {
  return (
    <span
      title="Bonificação ou subscrição sem custo informado: o preço médio está incompleto."
      className="bg-warn-bg text-warn-ink rounded-full px-2 py-0.5 text-xs font-semibold whitespace-nowrap"
    >
      custo a informar
    </span>
  );
}
