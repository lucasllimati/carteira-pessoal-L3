"use client";

import { useState } from "react";

import { CeilingForm } from "@/components/ceiling-form";
import { ClassAllocation } from "@/components/class-allocation";
import { CurrencySwitch } from "@/components/currency-switch";
import { EmptyPortfolio, SignedMoney } from "@/components/finance";
import { Modal } from "@/components/modal";
import { SaleSimulator } from "@/components/sale-simulator";
import { usePortfolio } from "@/components/portfolio-provider";
import { RegionTargetCard } from "@/components/region-target-card";
import { PortfolioUnavailable } from "@/components/service-status";
import { TickerTargetsForm } from "@/components/ticker-targets-form";
import type { AssetClass, Position, Sale } from "@/lib/api";
import { CLASS_LABEL } from "@/lib/classes";
import type { CurrencyCode } from "@/lib/format";
import { formatDate, formatMoney, formatQuantity } from "@/lib/format";
import type { SortKey } from "@/lib/positions";
import {
  SORT_LABEL,
  classCounts,
  filterPositions,
  positionTotals,
  sortPositions,
} from "@/lib/positions";
import { tickerTargetsSum } from "@/lib/rebalance";

import { BalanceCards, BalanceTable } from "./balance-view";
import { IssuesCard } from "./issues-card";
import { ResultCards, ResultTable } from "./result-view";
import { CostPending, td, th } from "./shared";
import { BTN_SECONDARY } from "@/components/ui";
import { EmptyState } from "@/components/card";

const SECONDARY = BTN_SECONDARY;
const FIELD =
  "border-line bg-bg focus-visible:outline-brand rounded-full border px-3.5 py-1.5 text-sm focus-visible:outline-2";

type View = "result" | "balance";

/** 6000 → "60"; 7250 → "72,5". */
function formatHundredths(value: number): string {
  return (value / 100).toLocaleString("pt-BR", { maximumFractionDigits: 2 });
}

export function PositionsView() {
  const { data, hidden, offline, status, activePortfolio } = usePortfolio();
  const [view, setView] = useState<View>("result");
  const [chosenCurrency, setChosenCurrency] = useState<CurrencyCode>("BRL");
  const [assetClass, setAssetClass] = useState<AssetClass | null>(null);
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState<SortKey>("value");
  const [adjusting, setAdjusting] = useState<Position | null>(null);
  const [targetsFor, setTargetsFor] = useState<AssetClass | null>(null);
  const [selling, setSelling] = useState(false);
  if (!data && offline) return <PortfolioUnavailable />;
  if (!data && status.kind === "loading") return <PositionsSkeleton />;
  if (!data || (data.positions.length === 0 && data.realized.length === 0)) {
    return <EmptyPortfolio />;
  }

  const currencies = [...new Set(data.positions.map((p) => p.currency))];
  const currency = currencies.includes(chosenCurrency) ? chosenCurrency : (currencies[0] ?? "BRL");
  const counts = classCounts(data.positions, currency);
  const selected =
    assetClass && counts.some((c) => c.assetClass === assetClass) ? assetClass : null;
  const inCurrency = data.positions.filter((p) => p.currency === currency);
  const rows = sortPositions(
    filterPositions(data.positions, { currency, assetClass: selected, search }),
    sort,
  );
  const summary = data.summary.find((s) => s.currency === currency);
  const targetsSum = selected ? tickerTargetsSum(data.ticker_targets, currency, selected) : null;

  return (
    <div className="flex flex-col gap-6">
      <h1 className="sr-only">Posições</h1>
      <IssuesCard />

      {data.positions.length > 0 && (
        <section aria-labelledby="ativos" className="flex flex-col gap-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2
              id="ativos"
              className="font-display flex items-baseline gap-2 text-xl font-semibold"
            >
              Ativos
              <span className="text-muted font-sans text-sm font-normal">
                {rows.length} de {inCurrency.length}
              </span>
            </h2>
            <div className="flex flex-wrap items-center gap-3">
              <CurrencySwitch
                options={currencies}
                value={currency}
                onChange={setChosenCurrency}
                tone="surface"
              />
              <ViewSwitch value={view} onChange={setView} />
              <button type="button" onClick={() => setSelling(true)} className={SECONDARY}>
                E se eu vender?
              </button>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div role="group" aria-label="Classe" className="flex flex-wrap gap-2">
              <Chip pressed={selected === null} onClick={() => setAssetClass(null)}>
                Todas <span className="opacity-70">{inCurrency.length}</span>
              </Chip>
              {counts.map(({ assetClass: value, count }) => (
                <Chip key={value} pressed={selected === value} onClick={() => setAssetClass(value)}>
                  {CLASS_LABEL[value]} <span className="opacity-70">{count}</span>
                </Chip>
              ))}
            </div>
            <div className="ml-auto flex flex-wrap items-center gap-2">
              <input
                type="search"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="Buscar código"
                aria-label="Buscar código"
                className={`${FIELD} w-40`}
              />
              <select
                aria-label="Ordenar por"
                value={sort}
                onChange={(event) => setSort(event.target.value as SortKey)}
                className={FIELD}
              >
                {(Object.keys(SORT_LABEL) as SortKey[]).map((key) => (
                  <option key={key} value={key}>
                    {SORT_LABEL[key]}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {rows.length > 0 && (
            <Totals
              rows={rows}
              currency={currency}
              hidden={hidden}
              showResult={data.quotes_requested}
              filtered={rows.length < inCurrency.length}
            />
          )}

          {view === "balance" &&
            (selected ? (
              <div className="flex flex-wrap items-center justify-between gap-3">
                {targetsSum !== null && targetsSum !== 10000 ? (
                  <p className="bg-warn-bg text-warn-ink rounded-2xl px-3 py-2 text-sm">
                    As metas dos ativos de {CLASS_LABEL[selected]} somam{" "}
                    {formatHundredths(targetsSum)}% (um ativo mudou de classe?). Até você ajustar,
                    cada meta vale na proporção da soma.
                  </p>
                ) : (
                  <span />
                )}
                <button type="button" onClick={() => setTargetsFor(selected)} className={SECONDARY}>
                  {targetsSum !== null ? "Ajustar" : "Definir"} metas dos ativos de{" "}
                  {CLASS_LABEL[selected]}
                </button>
              </div>
            ) : (
              <p className="text-muted text-sm">
                Escolha uma classe acima para definir as metas dos ativos dela.
              </p>
            ))}

          {rows.length === 0 ? (
            <div className="flex flex-wrap items-center gap-3 text-sm">
              <p className="text-muted">Nenhum ativo com esse filtro.</p>
              <button
                type="button"
                onClick={() => {
                  setAssetClass(null);
                  setSearch("");
                }}
                className={SECONDARY}
              >
                Limpar filtros
              </button>
            </div>
          ) : view === "result" ? (
            <>
              <ResultCards
                positions={rows}
                showMarket={data.quotes_requested}
                hidden={hidden}
                labelledBy="ativos"
                showClass={selected === null}
                netWorth={summary?.net_worth ?? null}
              />
              <ResultTable
                positions={rows}
                showMarket={data.quotes_requested}
                hidden={hidden}
                labelledBy="ativos"
                showClass={selected === null}
                netWorth={summary?.net_worth ?? null}
              />
            </>
          ) : (
            <>
              <BalanceCards
                positions={rows}
                hidden={hidden}
                labelledBy="ativos"
                onAdjust={setAdjusting}
                showClass={selected === null}
              />
              <BalanceTable
                positions={rows}
                hidden={hidden}
                labelledBy="ativos"
                onAdjust={setAdjusting}
                showClass={selected === null}
              />
            </>
          )}
          {view === "result" && data.quotes_requested && summary?.total_return && (
            <p className="text-muted text-sm">
              Resultado com proventos de toda a carteira em{" "}
              {currency === "BRL" ? "reais" : "dólares"}:{" "}
              <SignedMoney amount={summary.total_return} currency={currency} hidden={hidden} />
            </p>
          )}
        </section>
      )}

      <ClassAllocation slices={data.classes} hidden={hidden} />
      <RegionTargetCard
        key={activePortfolio?.id}
        brl={data.summary.find((s) => s.currency === "BRL")?.net_worth ?? "0.00"}
        usd={data.summary.find((s) => s.currency === "USD")?.net_worth ?? "0.00"}
        hidden={hidden}
      />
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
      <Modal open={selling} onClose={() => setSelling(false)} title="E se eu vender?">
        <SaleSimulator positions={data.positions} currency={currency} hidden={hidden} />
      </Modal>
      <Modal
        open={targetsFor !== null}
        onClose={() => setTargetsFor(null)}
        title={targetsFor ? `Metas dos ativos em ${CLASS_LABEL[targetsFor]}` : "Metas"}
      >
        {targetsFor && (
          <TickerTargetsForm
            key={`${currency}-${targetsFor}`}
            currency={currency}
            assetClass={targetsFor}
            positions={data.positions}
            targets={data.ticker_targets}
            onSaved={() => setTargetsFor(null)}
          />
        )}
      </Modal>
    </div>
  );
}

/** Totais do que a lista mostra (segue o filtro de classe e a busca). */
function Totals({
  rows,
  currency,
  hidden,
  showResult,
  filtered,
}: {
  rows: Position[];
  currency: CurrencyCode;
  hidden: boolean;
  showResult: boolean;
  filtered: boolean;
}) {
  const totals = positionTotals(rows);
  return (
    <div className="flex flex-col gap-2">
      <dl className="bg-surface grid grid-cols-2 gap-4 rounded-2xl p-4 sm:grid-cols-4">
        <div>
          <dt className="text-muted text-sm">Valor atual</dt>
          <dd className="text-lg font-semibold tabular-nums">
            {formatMoney(totals.value, currency, hidden)}
          </dd>
        </div>
        <div>
          <dt className="text-muted text-sm">Investido</dt>
          <dd className="text-lg font-semibold tabular-nums">
            {formatMoney(totals.cost, currency, hidden)}
          </dd>
        </div>
        {showResult && (
          <div>
            <dt className="text-muted text-sm">Resultado pela cotação</dt>
            <dd className="text-lg font-semibold tabular-nums">
              {totals.result === null ? (
                <span className="text-muted">sem cotação</span>
              ) : (
                <SignedMoney amount={totals.result} currency={currency} hidden={hidden} />
              )}
            </dd>
          </div>
        )}
        <div>
          <dt className="text-muted text-sm">Proventos recebidos</dt>
          <dd className="text-lg font-semibold tabular-nums">
            {formatMoney(totals.income, currency, hidden)}
          </dd>
        </div>
      </dl>
      {(filtered || (showResult && totals.withoutQuote > 0)) && (
        <p className="text-muted text-xs">
          {filtered && "Totais só dos ativos da lista abaixo (filtro ativo). "}
          {showResult &&
            totals.withoutQuote > 0 &&
            `${totals.withoutQuote} ${totals.withoutQuote === 1 ? "ativo sem cotação entra" : "ativos sem cotação entram"} no valor atual pelo custo.`}
        </p>
      )}
    </div>
  );
}

function PositionsSkeleton() {
  return (
    <div role="status" aria-busy="true" className="flex flex-col gap-6">
      <span className="sr-only">Carregando as posições…</span>
      <div className="bg-surface h-40 animate-pulse rounded-2xl" />
      <div className="bg-surface h-10 w-2/3 animate-pulse rounded-full" />
      <div className="bg-surface h-96 animate-pulse rounded-2xl" />
    </div>
  );
}

function Chip({
  pressed,
  onClick,
  children,
}: {
  pressed: boolean;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      aria-pressed={pressed}
      onClick={onClick}
      className={`focus-visible:outline-brand rounded-full border px-3 py-1.5 text-sm focus-visible:outline-2 ${
        pressed
          ? "bg-accent text-on-accent border-transparent font-semibold"
          : "border-line text-muted hover:text-ink"
      }`}
    >
      {children}
    </button>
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
        <EmptyState action={{ label: "Lançar uma venda", href: "/lancamentos" }}>
          Nenhuma venda registrada ainda.
        </EmptyState>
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
          <div
            role="region"
            aria-label="Vendas (role para o lado para ver todas as colunas)"
            tabIndex={0}
            className="bg-surface focus-visible:outline-brand hidden overflow-x-auto rounded-2xl focus-visible:outline-2 md:block"
          >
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
