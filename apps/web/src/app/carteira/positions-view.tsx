"use client";

import Link from "next/link";
import { useState } from "react";

import { CeilingForm } from "@/components/ceiling-form";
import { ClassAllocation } from "@/components/class-allocation";
import { EmptyPortfolio, SignedMoney } from "@/components/finance";
import { Modal } from "@/components/modal";
import { usePortfolio } from "@/components/portfolio-provider";
import { PortfolioUnavailable } from "@/components/service-status";
import { TickerTargetsForm } from "@/components/ticker-targets-form";
import type { AssetClass, ClassSlice, Position, Sale, TickerTarget } from "@/lib/api";
import { CLASS_LABEL, CLASSES_BY_CURRENCY } from "@/lib/classes";
import { tickerTargetsSum } from "@/lib/rebalance";
import type { CurrencyCode } from "@/lib/format";
import { formatDate, formatMoney, formatPercent, formatQuantity } from "@/lib/format";

import { BalanceCards, BalanceTable } from "./balance-view";
import { ResultCards, ResultTable } from "./result-view";
import { CostPending, td, th } from "./shared";

const SECTION_TITLE: Record<CurrencyCode, string> = { BRL: "No Brasil", USD: "No exterior" };
const SECONDARY =
  "border-line hover:bg-mist focus-visible:outline-brand rounded-full border px-3.5 py-1.5 text-sm font-semibold focus-visible:outline-2";

type View = "result" | "balance";

/** 6000 → "60"; 7250 → "72,5". */
function formatHundredths(value: number): string {
  return (value / 100).toLocaleString("pt-BR", { maximumFractionDigits: 2 });
}
type TargetsDialog = { currency: CurrencyCode; assetClass: AssetClass };

export function PositionsView() {
  const { data, hidden, offline } = usePortfolio();
  const [view, setView] = useState<View>("result");
  const [adjusting, setAdjusting] = useState<Position | null>(null);
  const [targetsFor, setTargetsFor] = useState<TargetsDialog | null>(null);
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
      {data.positions.length > 0 && <ViewSwitch value={view} onChange={setView} />}
      {data.summary
        .filter(({ currency }) => data.positions.some((p) => p.currency === currency))
        .map((summary) => (
          <CurrencySection
            key={summary.currency}
            currency={summary.currency}
            totalReturn={summary.total_return}
            positions={data.positions.filter((p) => p.currency === summary.currency)}
            slices={data.classes.filter((c) => c.currency === summary.currency)}
            showMarket={data.quotes_requested}
            hidden={hidden}
            view={view}
            onAdjust={setAdjusting}
            onTargets={(assetClass) => setTargetsFor({ currency: summary.currency, assetClass })}
            tickerTargets={data.ticker_targets}
          />
        ))}
      <SalesSection sales={data.realized} hidden={hidden} />
      <p className="text-muted max-w-prose text-xs">
        Preço médio inclui os custos informados. Resultado considera só a cotação; &quot;com
        proventos&quot; soma os proventos recebidos do ativo em todo o histórico. Preço teto e metas
        por ativo são seus critérios: o plano de aporte usa os dois. A classe de cada ativo é
        sugerida pelo código; troque se não estiver certa. Valores de apoio: confira com um contador
        antes de declarar.
      </p>
      <Modal
        open={adjusting !== null}
        onClose={() => setAdjusting(null)}
        title={adjusting ? `Preço teto de ${adjusting.ticker}` : "Preço teto"}
      >
        {adjusting && (
          <CeilingForm position={adjusting} hidden={hidden} onDone={() => setAdjusting(null)} />
        )}
      </Modal>
      <Modal
        open={targetsFor !== null}
        onClose={() => setTargetsFor(null)}
        title={targetsFor ? `Metas dos ativos em ${CLASS_LABEL[targetsFor.assetClass]}` : "Metas"}
      >
        {targetsFor && (
          <TickerTargetsForm
            key={`${targetsFor.currency}-${targetsFor.assetClass}`}
            currency={targetsFor.currency}
            assetClass={targetsFor.assetClass}
            positions={data.positions}
            targets={data.ticker_targets}
            onSaved={() => setTargetsFor(null)}
          />
        )}
      </Modal>
    </div>
  );
}

const VIEWS: { value: View; label: string }[] = [
  { value: "result", label: "Resultado" },
  { value: "balance", label: "Balanceamento" },
];

/** Troca entre ver o resultado de cada ativo e ver o balanceamento (meta e preço teto). */
function ViewSwitch({ value, onChange }: { value: View; onChange: (view: View) => void }) {
  return (
    <div
      role="group"
      aria-label="Visão das posições"
      className="bg-mist inline-flex self-start rounded-full p-1 text-sm font-medium"
    >
      {VIEWS.map((option) => {
        const selected = option.value === value;
        return (
          <button
            key={option.value}
            type="button"
            aria-pressed={selected}
            onClick={() => onChange(option.value)}
            className={`focus-visible:outline-brand rounded-full px-4 py-1.5 focus-visible:outline-2 focus-visible:outline-offset-2 ${
              selected ? "bg-accent text-on-accent" : "text-muted hover:text-ink"
            }`}
          >
            {option.label}
          </button>
        );
      })}
    </div>
  );
}

function CurrencySection({
  currency,
  totalReturn,
  positions,
  slices,
  showMarket,
  hidden,
  view,
  onAdjust,
  onTargets,
  tickerTargets,
}: {
  currency: CurrencyCode;
  totalReturn: string | null;
  positions: Position[];
  slices: ClassSlice[];
  showMarket: boolean;
  hidden: boolean;
  view: View;
  onAdjust: (position: Position) => void;
  onTargets: (assetClass: AssetClass) => void;
  tickerTargets: TickerTarget[];
}) {
  if (positions.length === 0) return null;
  const id = `posicoes-${currency}`;
  return (
    <section aria-labelledby={id} className="flex flex-col gap-6">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <h2 id={id} className="font-display flex items-baseline gap-2 text-2xl font-semibold">
          {SECTION_TITLE[currency]}
          <span className="text-muted font-sans text-sm font-normal">
            {positions.length} {positions.length === 1 ? "ativo" : "ativos"}
          </span>
        </h2>
        {view === "result" && showMarket && totalReturn !== null && (
          <p className="text-muted text-sm">
            Com proventos: <SignedMoney amount={totalReturn} currency={currency} hidden={hidden} />
          </p>
        )}
      </div>
      {CLASSES_BY_CURRENCY[currency].map((assetClass) => {
        const items = positions.filter((p) => p.asset_class === assetClass);
        if (items.length === 0) return null;
        return (
          <ClassGroup
            key={assetClass}
            assetClass={assetClass}
            slice={slices.find((s) => s.asset_class === assetClass)}
            positions={items}
            showMarket={showMarket}
            hidden={hidden}
            view={view}
            onAdjust={onAdjust}
            onTargets={() => onTargets(assetClass)}
            targetsSum={tickerTargetsSum(tickerTargets, currency, assetClass)}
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
  view,
  onAdjust,
  onTargets,
  targetsSum,
}: {
  assetClass: AssetClass;
  slice: ClassSlice | undefined;
  positions: Position[];
  showMarket: boolean;
  hidden: boolean;
  view: View;
  onAdjust: (position: Position) => void;
  onTargets: () => void;
  /** Soma das metas por ativo em centésimos (null = sem metas). */
  targetsSum: number | null;
}) {
  const id = `classe-${positions[0]?.currency}-${assetClass}`;
  const incomplete = targetsSum !== null && targetsSum !== 10000;
  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 px-1">
        <h3 id={id} className="text-lg font-semibold">
          {CLASS_LABEL[assetClass]}
          <span className="text-muted ml-2 text-sm font-normal">
            {positions.length} {positions.length === 1 ? "ativo" : "ativos"}
          </span>
        </h3>
        <div className="flex flex-wrap items-center gap-3">
          {slice && (
            <p className="text-muted text-sm tabular-nums">
              {formatMoney(slice.current_value, slice.currency, hidden)},{" "}
              {formatPercent(slice.weight_pct).replace("+", "")}
              {slice.target_pct !== null &&
                ` (meta ${formatPercent(slice.target_pct).replace("+", "")})`}
            </p>
          )}
          {view === "balance" && (
            <button type="button" onClick={onTargets} className={SECONDARY}>
              {targetsSum !== null ? "Ajustar metas dos ativos" : "Definir metas dos ativos"}
            </button>
          )}
        </div>
      </div>
      {view === "balance" && incomplete && (
        <p className="bg-warn-bg text-warn-ink rounded-2xl p-3 text-sm">
          As metas dos ativos desta classe somam {formatHundredths(targetsSum)}% (um ativo mudou de
          classe?). Até você ajustar, cada meta vale na proporção da soma, como no plano de aporte.
        </p>
      )}
      {view === "result" ? (
        <>
          <ResultCards
            positions={positions}
            showMarket={showMarket}
            hidden={hidden}
            labelledBy={id}
          />
          <ResultTable
            positions={positions}
            showMarket={showMarket}
            hidden={hidden}
            labelledBy={id}
          />
        </>
      ) : (
        <>
          <BalanceCards positions={positions} hidden={hidden} labelledBy={id} onAdjust={onAdjust} />
          <BalanceTable positions={positions} hidden={hidden} labelledBy={id} onAdjust={onAdjust} />
        </>
      )}
    </div>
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
