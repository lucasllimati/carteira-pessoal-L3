"use client";

import { EmptyPortfolio, SignedMoney, SignedPercent } from "@/components/finance";
import { usePortfolio } from "@/components/portfolio-provider";
import { PortfolioUnavailable } from "@/components/service-status";
import type { Position, Sale } from "@/lib/api";
import { formatDate, formatMoney, formatPercent, formatQuantity } from "@/lib/format";

const SECTION_TITLE = { BRL: "No Brasil", USD: "No exterior" } as const;

export function PositionsView() {
  const { data, hidden, offline } = usePortfolio();
  if (!data && offline) return <PortfolioUnavailable />;
  if (!data || (data.positions.length === 0 && data.realized.length === 0)) {
    return <EmptyPortfolio />;
  }

  return (
    <div className="flex flex-col gap-10">
      <h1 className="sr-only">Posições</h1>
      {data.summary.map(({ currency }) => (
        <PositionsSection
          key={currency}
          title={SECTION_TITLE[currency]}
          positions={data.positions.filter((p) => p.currency === currency)}
          showMarket={data.quotes_requested}
          hidden={hidden}
        />
      ))}
      <SalesSection sales={data.realized} hidden={hidden} />
      <p className="text-muted max-w-prose text-xs">
        Preço médio inclui os custos informados. Resultado não realizado considera só a cotação, sem
        proventos. Valores de apoio: confira com um contador antes de declarar.
      </p>
    </div>
  );
}

const th = "px-4 py-3 font-medium whitespace-nowrap";
const td = "px-4 py-3.5 text-right tabular-nums whitespace-nowrap";
const weight = (p: Position) => formatPercent(p.weight_pct).replace("+", "");

function SectionTitle({ id, title, count }: { id: string; title: string; count: number }) {
  return (
    <h2 id={id} className="font-display mb-3 flex items-baseline gap-2 text-xl font-semibold">
      {title}
      <span className="text-muted font-sans text-sm font-normal">
        {count} {count === 1 ? "ativo" : "ativos"}
      </span>
    </h2>
  );
}

function PositionsSection({
  title,
  positions,
  showMarket,
  hidden,
}: {
  title: string;
  positions: Position[];
  showMarket: boolean;
  hidden: boolean;
}) {
  if (positions.length === 0) return null;
  const id = `posicoes-${title}`;
  return (
    <section aria-labelledby={id}>
      <SectionTitle id={id} title={title} count={positions.length} />

      {/* Celular: um cartão por ativo, sem rolagem lateral. */}
      <ul className="flex flex-col gap-2 md:hidden">
        {positions.map((p) => (
          <li key={p.ticker} className="bg-surface rounded-2xl p-4">
            <div className="flex items-baseline justify-between gap-3">
              <span className="font-semibold">{p.ticker}</span>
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
          </li>
        ))}
      </ul>

      <div className="bg-surface hidden overflow-x-auto rounded-2xl md:block">
        <table className="w-full text-sm">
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
                Custo
              </th>
              {showMarket && (
                <th scope="col" className={`${th} text-right`}>
                  Valor atual
                </th>
              )}
              {showMarket && (
                <th scope="col" className={`${th} text-right`}>
                  Resultado
                </th>
              )}
              <th scope="col" className={`${th} text-right`}>
                % da carteira
              </th>
            </tr>
          </thead>
          <tbody className="divide-line divide-y">
            {positions.map((p) => (
              <tr key={p.ticker} className="hover:bg-mist/60">
                <th scope="row" className="px-4 py-3.5 text-left font-semibold">
                  {p.ticker}
                </th>
                <td className={td}>{formatQuantity(p.quantity, hidden)}</td>
                <td className={td}>{formatMoney(p.average_cost, p.currency, hidden)}</td>
                {showMarket && (
                  <td className={td}>
                    {p.market_price === null ? (
                      <span className="text-muted">indisponível</span>
                    ) : (
                      <>
                        {formatMoney(p.market_price, p.currency)}
                        {p.day_change_pct !== null && (
                          <span className="block text-xs">
                            <SignedPercent value={p.day_change_pct} suffix="hoje" />
                          </span>
                        )}
                      </>
                    )}
                  </td>
                )}
                <td className={td}>{formatMoney(p.total_cost, p.currency, hidden)}</td>
                {showMarket && (
                  <td className={td}>
                    {p.market_value === null
                      ? "—"
                      : formatMoney(p.market_value, p.currency, hidden)}
                  </td>
                )}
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
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function SalesSection({ sales, hidden }: { sales: Sale[]; hidden: boolean }) {
  return (
    <section aria-labelledby="vendas">
      <h2 id="vendas" className="font-display mb-3 flex items-baseline gap-2 text-xl font-semibold">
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
                  <span className="font-semibold">{s.ticker}</span>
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
                      {s.ticker}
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
