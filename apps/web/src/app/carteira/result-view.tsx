"use client";

import { AssetLink } from "@/components/asset-link";
import { AssetName } from "@/components/asset-name";
import { SignedMoney, SignedPercent } from "@/components/finance";
import type { Position } from "@/lib/api";
import { CLASS_LABEL } from "@/lib/classes";
import { formatMoney, formatPercent, formatQuantity, isNegative } from "@/lib/format";
import { wholeWeight } from "@/lib/weights";

import { CostPending, td, th } from "./shared";

const weight = (p: Position) => formatPercent(p.weight_pct).replace("+", "");
/** Peso na carteira inteira (bolsa + renda fixa e outros, sem a reserva); `null` sem total. */
const whole = (p: Position, netWorth: string | null) => {
  const pct = wholeWeight(p, netWorth);
  return pct === null ? null : formatPercent(pct).replace("+", "");
};
const hasIncome = (p: Position) => p.income_received !== "0.00";

/** Visão "Resultado": cotação e variação do dia, aplicado, mercado e resultado com proventos. */
export function ResultCards({
  positions,
  showMarket,
  hidden,
  labelledBy,
  showClass = false,
  netWorth = null,
}: {
  positions: Position[];
  showMarket: boolean;
  hidden: boolean;
  labelledBy: string;
  showClass?: boolean;
  /** Patrimônio da moeda (`summary.net_worth`) para o peso na carteira inteira. */
  netWorth?: string | null;
}) {
  return (
    <ul aria-labelledby={labelledBy} className="flex flex-col gap-2 md:hidden">
      {positions.map((p) => (
        <li key={p.ticker} className="bg-surface flex flex-col gap-3 rounded-2xl p-4">
          <div>
            <div className="flex items-baseline justify-between gap-3">
              <span className="flex items-center gap-2 font-semibold">
                <AssetLink ticker={p.ticker} />
                {p.cost_pending && <CostPending />}
              </span>
              <span className="font-semibold tabular-nums">
                {formatMoney(p.market_value ?? p.total_cost, p.currency, hidden)}
              </span>
            </div>
            <AssetName name={p.name} ticker={p.ticker} />
            <p className="text-muted mt-1 text-sm tabular-nums">
              {showClass && `${CLASS_LABEL[p.asset_class]}, `}
              {formatQuantity(p.quantity, hidden)} a{" "}
              {formatMoney(p.average_cost, p.currency, hidden)} · aplicado{" "}
              {formatMoney(p.total_cost, p.currency, hidden)}
            </p>
            {showMarket && p.market_price !== null && (
              <p className="text-muted mt-0.5 text-sm tabular-nums">
                Cotação {formatMoney(p.market_price, p.currency, hidden)}
                <DayChange position={p} hidden={hidden} />
              </p>
            )}
          </div>
          {showMarket && p.unrealized_profit !== null ? (
            <dl className="grid grid-cols-2 gap-3 text-sm">
              <div>
                <dt className="text-muted text-xs">Resultado</dt>
                <dd className="flex flex-wrap items-baseline gap-x-2">
                  <SignedMoney amount={p.unrealized_profit} currency={p.currency} hidden={hidden} />
                  {p.unrealized_pct !== null && (
                    <SignedPercent value={p.unrealized_pct} hidden={hidden} />
                  )}
                </dd>
              </div>
              <div>
                <dt className="text-muted text-xs">Com proventos</dt>
                <dd className="flex flex-wrap items-baseline gap-x-2">
                  {p.total_return === null ? (
                    "—"
                  ) : (
                    <>
                      <SignedMoney amount={p.total_return} currency={p.currency} hidden={hidden} />
                      {p.total_return_pct !== null && (
                        <SignedPercent value={p.total_return_pct} hidden={hidden} />
                      )}
                    </>
                  )}
                </dd>
              </div>
            </dl>
          ) : (
            <p className="text-muted text-sm">
              Pelo custo
              {hasIncome(p) &&
                ` · proventos recebidos ${formatMoney(p.income_received, p.currency, hidden)}`}
            </p>
          )}
          <p className="text-muted text-xs tabular-nums">
            {weight(p)} da bolsa
            {whole(p, netWorth) !== null && ` · ${whole(p, netWorth)} da carteira inteira`}
          </p>
        </li>
      ))}
    </ul>
  );
}

export function ResultTable({
  positions,
  showMarket,
  hidden,
  labelledBy,
  showClass = false,
  netWorth = null,
}: {
  positions: Position[];
  showMarket: boolean;
  hidden: boolean;
  labelledBy: string;
  showClass?: boolean;
  /** Patrimônio da moeda (`summary.net_worth`) para o peso na carteira inteira. */
  netWorth?: string | null;
}) {
  return (
    <div
      role="region"
      aria-label="Tabela de ativos (role para o lado para ver todas as colunas)"
      tabIndex={0}
      className="bg-surface focus-visible:outline-brand hidden overflow-x-auto rounded-2xl focus-visible:outline-2 md:block"
    >
      <table aria-labelledby={labelledBy} className="w-full text-sm">
        <thead className="border-line text-muted border-b text-left">
          <tr>
            <th scope="col" className={th}>
              Ativo
            </th>
            {showMarket && (
              <th scope="col" className={`${th} text-right`}>
                Cotação
              </th>
            )}
            <th scope="col" className={`${th} text-right`}>
              Valor aplicado (custo)
            </th>
            {showMarket && (
              <th scope="col" className={`${th} text-right`}>
                Valor de mercado
              </th>
            )}
            {showMarket && (
              <th scope="col" className={`${th} text-right`}>
                Resultado
              </th>
            )}
            <th scope="col" className={`${th} text-right`}>
              {showMarket ? "Com proventos" : "Proventos recebidos"}
            </th>
            <th scope="col" className={`${th} text-right`}>
              <span className="block">% da bolsa</span>
              <span className="block text-xs font-normal">e da carteira inteira</span>
            </th>
          </tr>
        </thead>
        <tbody className="divide-line divide-y">
          {positions.map((p) => (
            <tr key={p.ticker} className="hover:bg-mist/60">
              <th scope="row" className="px-4 py-3.5 text-left font-semibold">
                <span className="flex items-center gap-2">
                  <AssetLink ticker={p.ticker} />
                  {p.cost_pending && <CostPending />}
                </span>
                <AssetName name={p.name} ticker={p.ticker} />
                <span className="text-muted block text-xs font-normal whitespace-nowrap tabular-nums">
                  {showClass && `${CLASS_LABEL[p.asset_class]}, `}
                  {formatQuantity(p.quantity, hidden)} a{" "}
                  {formatMoney(p.average_cost, p.currency, hidden)}
                </span>
              </th>
              {showMarket && (
                <td className={td}>
                  {p.market_price === null ? (
                    <span className="text-muted">indisponível</span>
                  ) : (
                    <>
                      {formatMoney(p.market_price, p.currency, hidden)}
                      <span className="block text-xs">
                        <DayChange position={p} hidden={hidden} block />
                      </span>
                    </>
                  )}
                </td>
              )}
              <td className={td}>{formatMoney(p.total_cost, p.currency, hidden)}</td>
              {showMarket && (
                <td className={td}>
                  {p.market_value === null ? "—" : formatMoney(p.market_value, p.currency, hidden)}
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
              <td className={td}>
                {showMarket ? (
                  p.total_return === null ? (
                    "—"
                  ) : (
                    <>
                      <SignedMoney amount={p.total_return} currency={p.currency} hidden={hidden} />
                      <span className="text-muted block text-xs">
                        {p.total_return_pct !== null && (
                          <SignedPercent value={p.total_return_pct} hidden={hidden} />
                        )}
                        {hasIncome(p) &&
                          ` · ${formatMoney(p.income_received, p.currency, hidden)} em proventos`}
                      </span>
                    </>
                  )
                ) : hasIncome(p) ? (
                  formatMoney(p.income_received, p.currency, hidden)
                ) : (
                  <span className="text-muted">—</span>
                )}
              </td>
              <td className={`${td} text-muted`}>
                <span className="block">{weight(p)}</span>
                {whole(p, netWorth) !== null && (
                  <span className="block text-xs">{whole(p, netWorth)} do total</span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** "+0,50% hoje (+R$ 5,97)": variação do dia em % e no valor da posição. */
function DayChange({
  position,
  hidden,
  block = false,
}: {
  position: Position;
  hidden: boolean;
  block?: boolean;
}) {
  if (position.day_change_pct === null) return null;
  return (
    <span className={block ? "" : "ml-1"}>
      {!block && "· "}
      <SignedPercent value={position.day_change_pct} suffix="hoje" />
      {position.day_change !== null && !hidden && (
        <span className={isNegative(position.day_change) ? "text-loss" : "text-gain"}>
          {" "}
          ({isNegative(position.day_change) ? "" : "+"}
          {formatMoney(position.day_change, position.currency)})
        </span>
      )}
    </span>
  );
}
