"use client";

import Link from "next/link";

import { AllocationBar } from "@/components/allocation-bar";
import { CURRENCY_NAME, EmptyPortfolio, SignedMoney, SignedPercent } from "@/components/finance";
import { usePortfolio } from "@/components/portfolio-provider";
import { PortfolioUnavailable } from "@/components/service-status";
import type { CurrencySummary, Portfolio, Position } from "@/lib/api";
import { formatMoney } from "@/lib/format";

export function Overview() {
  const { data, hidden, quotes, status, offline } = usePortfolio();

  if (!data) {
    if (offline) return <PortfolioUnavailable />;
    return status.kind === "loading" ? (
      <p className="text-muted animate-pulse">{status.message}</p>
    ) : (
      <EmptyPortfolio />
    );
  }
  if (data.positions.length === 0 && data.realized.length === 0) return <EmptyPortfolio />;

  return (
    <div className="flex flex-col gap-10">
      {data.summary.map((summary) => (
        <CurrencySection
          key={summary.currency}
          summary={summary}
          positions={data.positions.filter((p) => p.currency === summary.currency)}
          data={data}
          hidden={hidden}
        />
      ))}
      {!quotes && (
        <p className="bg-mist text-muted rounded-xl px-4 py-3 text-sm">
          Valores a preço de custo. Para ver valor de mercado e rentabilidade, ative{" "}
          <Link href="/importar" className="text-petrol font-medium underline">
            Buscar cotações atuais
          </Link>
          .
        </p>
      )}
    </div>
  );
}

function CurrencySection({
  summary,
  positions,
  data,
  hidden,
}: {
  summary: CurrencySummary;
  positions: Position[];
  data: Portfolio;
  hidden: boolean;
}) {
  const { currency } = summary;
  const hasMarket = data.quotes_requested && summary.market_value !== null;
  const movers = positions
    .filter((p) => p.day_change_pct !== null)
    .sort((a, b) => Math.abs(Number(b.day_change_pct)) - Math.abs(Number(a.day_change_pct)))
    .slice(0, 4);

  return (
    <section aria-labelledby={`patrimonio-${currency}`} className="flex flex-col gap-6">
      <div className="flex flex-col gap-1">
        <h2 id={`patrimonio-${currency}`} className="text-muted text-sm font-medium">
          Patrimônio estimado {CURRENCY_NAME[currency]}
        </h2>
        <p className="text-4xl font-semibold tracking-tight tabular-nums sm:text-5xl">
          {formatMoney(summary.current_value, currency, hidden)}
        </p>
        {summary.positions_without_quote > 0 && hasMarket && (
          <p className="text-muted text-xs">
            {summary.positions_without_quote} ativo(s) sem cotação entram pelo custo.
          </p>
        )}
      </div>

      <dl className="border-line bg-line grid gap-px overflow-hidden rounded-xl border sm:grid-cols-3">
        <Stat label="Custo da carteira">
          <span className="tabular-nums">{formatMoney(summary.total_cost, currency, hidden)}</span>
        </Stat>
        <Stat label="Resultado não realizado">
          {hasMarket && summary.unrealized_profit !== null ? (
            <SignedMoney amount={summary.unrealized_profit} currency={currency} hidden={hidden} />
          ) : (
            <span className="text-muted text-sm">Ative as cotações</span>
          )}
        </Stat>
        <Stat label="Lucro realizado nas vendas">
          <SignedMoney amount={summary.realized_profit} currency={currency} hidden={hidden} />
        </Stat>
      </dl>

      <div className="border-line bg-surface rounded-xl border p-5">
        <div className="mb-4 flex items-baseline justify-between gap-4">
          <h3 className="font-semibold">Onde está o dinheiro</h3>
          <Link href="/carteira" className="text-petrol text-sm font-medium hover:underline">
            Ver posições
          </Link>
        </div>
        <AllocationBar positions={positions} currency={currency} hidden={hidden} />
      </div>

      {movers.length > 0 && (
        <div className="border-line bg-surface rounded-xl border p-5">
          <h3 className="mb-3 font-semibold">Maiores variações hoje</h3>
          <ul className="divide-line divide-y">
            {movers.map((p) => (
              <li key={p.ticker} className="flex items-center justify-between py-2.5 text-sm">
                <span className="font-medium">{p.ticker}</span>
                <span className="flex items-center gap-4">
                  <span className="text-muted tabular-nums">
                    {p.market_price && formatMoney(p.market_price, currency)}
                  </span>
                  <span className="w-20 text-right">
                    <SignedPercent value={p.day_change_pct ?? "0"} />
                  </span>
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}

function Stat({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="bg-surface flex flex-col gap-1 p-4">
      <dt className="text-muted text-sm">{label}</dt>
      <dd className="text-lg font-semibold">{children}</dd>
    </div>
  );
}
