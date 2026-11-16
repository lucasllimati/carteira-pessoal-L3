"use client";

import { EmptyPortfolio, SignedMoney, SignedPercent } from "@/components/finance";
import { usePortfolio } from "@/components/portfolio-provider";
import { PortfolioUnavailable } from "@/components/service-status";
import type { Position, Sale } from "@/lib/api";
import { formatDate, formatMoney, formatPercent, formatQuantity } from "@/lib/format";

export function PositionsView() {
  const { data, hidden, offline } = usePortfolio();
  if (!data && offline) return <PortfolioUnavailable />;
  if (!data || (data.positions.length === 0 && data.realized.length === 0)) {
    return <EmptyPortfolio />;
  }

  const currencies = data.summary.map((s) => s.currency);
  return (
    <div className="flex flex-col gap-10">
      {currencies.map((currency) => (
        <PositionsTable
          key={currency}
          title={currency === "BRL" ? "Ativos no Brasil" : "Ativos no exterior"}
          positions={data.positions.filter((p) => p.currency === currency)}
          showMarket={data.quotes_requested}
          hidden={hidden}
        />
      ))}
      <SalesTable sales={data.realized} hidden={hidden} />
      <p className="text-muted text-xs">
        Preço médio inclui os custos informados. Resultado não realizado considera só a cotação, sem
        proventos. Valores de apoio: confira com um contador antes de declarar.
      </p>
    </div>
  );
}

const th = "px-4 py-2.5 font-medium whitespace-nowrap";
const td = "px-4 py-3 text-right tabular-nums whitespace-nowrap";

function PositionsTable({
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
  return (
    <section aria-labelledby={`tabela-${title}`}>
      <h2 id={`tabela-${title}`} className="mb-3 text-lg font-semibold">
        {title} <span className="text-muted font-normal">({positions.length})</span>
      </h2>
      <div className="border-line bg-surface overflow-x-auto rounded-xl border">
        <table className="w-full min-w-[44rem] text-sm">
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
              <tr key={p.ticker} className="hover:bg-mist/50">
                <th scope="row" className="px-4 py-3 text-left font-semibold">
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
                <td className={td}>{formatPercent(p.weight_pct).replace("+", "")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function SalesTable({ sales, hidden }: { sales: Sale[]; hidden: boolean }) {
  return (
    <section aria-labelledby="vendas">
      <h2 id="vendas" className="mb-3 text-lg font-semibold">
        Vendas realizadas <span className="text-muted font-normal">({sales.length})</span>
      </h2>
      {sales.length === 0 ? (
        <p className="text-muted text-sm">Nenhuma venda no arquivo.</p>
      ) : (
        <div className="border-line bg-surface overflow-x-auto rounded-xl border">
          <table className="w-full min-w-[40rem] text-sm">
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
                <tr key={`${s.trade_date}-${s.ticker}-${index}`} className="hover:bg-mist/50">
                  <td className="px-4 py-3 tabular-nums">{formatDate(s.trade_date)}</td>
                  <th scope="row" className="px-4 py-3 text-left font-semibold">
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
      )}
    </section>
  );
}
