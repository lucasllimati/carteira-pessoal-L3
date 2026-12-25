"use client";

import { TermHint } from "@/components/term-hint";
import { useState } from "react";

import { AssetLink } from "@/components/asset-link";
import { AssetName } from "@/components/asset-name";
import { usePortfolio } from "@/components/portfolio-provider";
import * as api from "@/lib/api";
import type { AssetClass, Position } from "@/lib/api";
import { CLASS_LABEL, CLASSES_BY_CURRENCY } from "@/lib/classes";
import { formatMoney, formatPercent } from "@/lib/format";
import { ceilingStatus, targetGap } from "@/lib/rebalance";

import { CostPending, td, th } from "./shared";
import { ROW_ACTION } from "@/components/ui";

const percent = (value: string) => formatPercent(value).replace("+", "");

/** Visão "Balanceamento": % na classe, meta, quanto falta e preço teto de cada ativo. */
export function BalanceCards({
  positions,
  hidden,
  labelledBy,
  onAdjust,
  showClass = false,
}: {
  positions: Position[];
  hidden: boolean;
  labelledBy: string;
  onAdjust: (position: Position) => void;
  showClass?: boolean;
}) {
  return (
    <ul aria-labelledby={labelledBy} className="flex flex-col gap-2 md:hidden">
      {positions.map((p) => (
        <li key={p.ticker} className="bg-surface flex flex-col gap-3 rounded-2xl p-4">
          <div className="flex items-baseline justify-between gap-3">
            <span className="flex items-center gap-2 font-semibold">
              <AssetLink ticker={p.ticker} />
              {p.cost_pending && <CostPending />}
              {showClass && (
                <span className="text-muted text-xs font-normal">{CLASS_LABEL[p.asset_class]}</span>
              )}
            </span>
            <span className="font-semibold tabular-nums">
              {formatMoney(p.market_value ?? p.total_cost, p.currency, hidden)}
            </span>
          </div>
          <AssetName name={p.name} ticker={p.ticker} />
          <dl className="grid grid-cols-2 gap-3 text-sm">
            <div>
              <dt className="text-muted text-xs">Na classe</dt>
              <dd className="tabular-nums">
                {percent(p.class_weight_pct)}
                {p.target_pct !== null && (
                  <span className="text-muted"> · alvo {percent(p.target_pct)}</span>
                )}
              </dd>
              <dd className="text-xs">
                <GapText position={p} hidden={hidden} />
              </dd>
            </div>
            <div>
              <dt className="text-muted text-xs">
                Preço teto <TermHint term="Preço teto" />
              </dt>
              <dd className="tabular-nums">
                {p.ceiling_price === null ? (
                  <span className="text-muted">não definido</span>
                ) : (
                  formatMoney(p.ceiling_price, p.currency, hidden)
                )}
              </dd>
              <dd className="text-xs">
                <CeilingText position={p} />
              </dd>
            </div>
          </dl>
          <div className="flex flex-wrap items-start gap-2">
            <ClassSelect position={p} className="min-w-0 flex-1" />
            <button
              type="button"
              onClick={() => onAdjust(p)}
              aria-label={`Ajustar preço teto de ${p.ticker}`}
              className={ROW_ACTION}
            >
              Preço teto
            </button>
          </div>
        </li>
      ))}
    </ul>
  );
}

export function BalanceTable({
  positions,
  hidden,
  labelledBy,
  onAdjust,
  showClass = false,
}: {
  positions: Position[];
  hidden: boolean;
  labelledBy: string;
  onAdjust: (position: Position) => void;
  showClass?: boolean;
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
            <th scope="col" className={`${th} text-right`}>
              Valor atual
            </th>
            <th scope="col" className={`${th} text-right`}>
              Na classe
            </th>
            <th scope="col" className={`${th} text-right`}>
              Peso-alvo
            </th>
            <th scope="col" className={`${th} text-right`}>
              Até o peso-alvo
            </th>
            <th scope="col" className={`${th} text-right`}>
              Preço teto
            </th>
            <th scope="col" className={th}>
              Classe
            </th>
            <th scope="col" className={th}>
              <span className="sr-only">Ações</span>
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
                {showClass && (
                  <span className="text-muted block text-xs font-normal">
                    {CLASS_LABEL[p.asset_class]}
                  </span>
                )}
              </th>
              <td className={td}>
                {formatMoney(p.market_value ?? p.total_cost, p.currency, hidden)}
              </td>
              <td className={td}>{percent(p.class_weight_pct)}</td>
              <td className={td}>
                {p.target_pct === null ? (
                  <span className="text-muted">—</span>
                ) : (
                  percent(p.target_pct)
                )}
              </td>
              <td className={td}>
                <GapText position={p} hidden={hidden} />
              </td>
              <td className={td}>
                {p.ceiling_price === null ? (
                  <span className="text-muted">—</span>
                ) : (
                  <>
                    {formatMoney(p.ceiling_price, p.currency, hidden)}
                    <span className="block text-xs">
                      <CeilingText position={p} />
                    </span>
                  </>
                )}
              </td>
              <td className="px-4 py-2.5">
                <ClassSelect position={p} />
              </td>
              <td className="px-4 py-2.5">
                <button
                  type="button"
                  onClick={() => onAdjust(p)}
                  aria-label={`Ajustar preço teto de ${p.ticker}`}
                  className={ROW_ACTION}
                >
                  Preço teto
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** "faltam R$ 120,00" / "R$ 120,00 acima" / "na meta"; sem meta, nada. */
function GapText({ position, hidden }: { position: Position; hidden: boolean }) {
  const gap = targetGap(position.target_gap);
  if (gap === null) return <span className="text-muted">sem peso-alvo</span>;
  if (gap.kind === "on_target") return <span className="text-muted">no peso-alvo</span>;
  const amount = formatMoney(gap.amount, position.currency, hidden);
  return gap.kind === "missing" ? (
    <span className="text-brand">faltam {amount}</span>
  ) : (
    <span className="text-accent-ink">{amount} acima</span>
  );
}

/** "20,00% abaixo do teto" / "7,14% acima do teto" (precisa de cotação). */
function CeilingText({ position }: { position: Position }) {
  if (position.ceiling_price === null) return null;
  const status = ceilingStatus(position.ceiling_gap_pct);
  if (status === null) return <span className="text-muted">sem cotação</span>;
  if (status.kind === "at") return <span className="text-muted">no teto</span>;
  return status.kind === "below" ? (
    <span className="text-brand">{percent(status.pct)} abaixo do teto</span>
  ) : (
    <span className="text-accent-ink">{percent(status.pct)} acima do teto</span>
  );
}

/** Troca a classe do ativo na hora (a API confere se combina com a moeda). */
export function ClassSelect({
  position,
  className = "",
}: {
  position: Position;
  className?: string;
}) {
  const { refresh, portfolios } = usePortfolio();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // A classe é da pessoa, não da carteira: com várias carteiras, a troca vale em todas.
  const everywhere = portfolios.length > 1 ? " (vale para todas as suas carteiras)" : "";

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
        aria-label={`Classe de ${position.ticker}${everywhere}`}
        title={everywhere ? "A classe vale para todas as suas carteiras" : undefined}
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
