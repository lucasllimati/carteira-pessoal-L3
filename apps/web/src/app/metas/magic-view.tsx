"use client";

import { useCallback, useState } from "react";

import { ContributionPlanCard } from "@/components/contribution-plan-card";
import { GoalTypes } from "@/components/goal-types";
import { QuotesInvite } from "@/components/quotes-invite";
import { CurrencySwitch, MoneyFilter } from "@/components/currency-switch";
import { useMoneyView } from "@/components/use-money-view";
import { EmptyScreen } from "@/components/finance";
import { HowItWorks } from "@/components/how-it-works";
import { LoadError } from "@/components/load-error";
import { Modal } from "@/components/modal";
import { usePortfolio } from "@/components/portfolio-provider";
import { RevealGate } from "@/components/reveal-gate";
import { PRIMARY } from "@/components/trade-form";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import type { MagicAsset, MagicBasisKey, MagicReport } from "@/lib/api";
import type { ClassKey } from "@/lib/class-key";
import type { CurrencyCode } from "@/lib/format";
import { formatMoney } from "@/lib/format";
import type { MagicSort } from "@/lib/magic";
import {
  BASES,
  BASIS_LABEL,
  MAGIC_SORT_LABEL,
  basisExplanation,
  classCountsOf,
  filterAssets,
  goalsSummary,
  magicInReais,
  magicSummary,
  sortAssets,
} from "@/lib/magic";
import { whenFree } from "@/lib/when-free";

import { AssetList } from "./asset-list";
import { ContributionCard } from "./contribution-card";
import { GoalForm } from "./goal-form";
import { MonthDetail } from "./month-detail";
import { BTN_SECONDARY } from "@/components/ui";
import { Segmented } from "@/components/segmented";

const SECONDARY = BTN_SECONDARY;
const FIELD =
  "border-line bg-bg focus-visible:outline-brand rounded-full border px-3.5 py-1.5 text-sm focus-visible:outline-2";

export function MagicView() {
  const { quotes, hidden } = usePortfolio();
  const load = useCallback(() => whenFree(() => api.getMagicNumber(quotes)), [quotes]);
  const { state, reload } = useResource(load);

  if (state.kind === "loading") return <Skeleton />;
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  if (state.data.assets.length === 0)
    return (
      <div className="flex flex-col gap-6">
        <h1 className="sr-only">Número mágico</h1>
        <EmptyScreen title="Quantas cotas faltam para comprar mais uma?">
          O número mágico é quantas cotas você precisa ter para o rendimento delas comprar outra. A
          conta de cada ativo aparece quando a carteira tem compras e proventos.
        </EmptyScreen>
        {/* Quem só tem renda fixa também combina um aporte. */}
        <ContributionPlanCard currency="BRL" hidden={hidden} />
      </div>
    );
  return <Report report={state.data} reload={reload} />;
}

function Report({ report, reload }: { report: MagicReport; reload: () => Promise<void> }) {
  const { hidden, quotes, data } = usePortfolio();
  const [basis, setBasis] = useState<MagicBasisKey>("year_average");
  const [assetClass, setAssetClass] = useState<ClassKey | null>(null);
  // Em "Tudo", o aporte continua sendo numa moeda de cada vez.
  const [planCurrency, setPlanCurrency] = useState<CurrencyCode>("BRL");
  const [sort, setSort] = useState<MagicSort>("ticker");
  const [selected, setSelected] = useState<ReadonlySet<string>>(new Set());
  const [editing, setEditing] = useState<string[] | null>(null);
  const [detail, setDetail] = useState<string | null>(null);

  const custom = new Map((data?.positions ?? []).map((p) => [p.ticker, p.custom_class]));
  const assets = report.assets.map((a) => ({ ...a, custom_class: custom.get(a.ticker) ?? null }));
  const view = useMoneyView([...new Set(assets.map((a) => a.currency))].sort());
  const { all, currency, rate } = view;
  const only = all ? null : currency;
  const planIn = all ? planCurrency : currency;
  const comparable = rate === null ? assets : assets.map((a) => magicInReais(a, rate));
  const inCurrency = filterAssets(comparable, { currency: only, assetClass: null });
  const counts = classCountsOf(assets, only);
  const chosenClass = assetClass && counts.some((c) => c.key === assetClass) ? assetClass : null;
  const find = (ticker: string) => assets.find((a) => a.ticker === ticker);
  const rows = sortAssets(
    filterAssets(comparable, { currency: only, assetClass: chosenClass }),
    sort,
    basis,
    // A ordem compara em reais; a linha mostra o ativo na moeda dele.
  ).flatMap((a) => find(a.ticker) ?? []);
  // Só vale o que está na tela: filtrar ou trocar a moeda não deixa ativo escondido marcado.
  const marked = rows.filter((a) => selected.has(a.ticker)).map((a) => a.ticker);
  const detailed: MagicAsset | undefined = detail ? find(detail) : undefined;

  const toggle = (ticker: string) =>
    setSelected((current) => {
      const next = new Set(current);
      if (!next.delete(ticker)) next.add(ticker);
      return next;
    });
  const toggleAll = () =>
    setSelected(marked.length === rows.length ? new Set() : new Set(rows.map((a) => a.ticker)));

  async function saved() {
    setEditing(null);
    setSelected(new Set());
    await reload();
  }

  return (
    <div className="flex flex-col gap-6">
      <h1 className="sr-only">Número mágico</h1>
      <p className="text-muted max-w-prose">
        <strong className="text-ink">Número mágico</strong> é quantas cotas você precisa ter para o
        rendimento delas comprar mais uma.
      </p>
      <HowItWorks>
        Marque um ou vários ativos para definir uma meta por quantidade ou por valor. Sem meta sua,
        a meta é o próximo nível: quantas cotas por mês o rendimento compra. Os níveis usam o que já
        foi pago: são uma meta, não uma promessa de renda.
      </HowItWorks>
      <GoalTypes />

      {!quotes && (
        <QuotesInvite
          tone="warn"
          reason="Sem cotações, as contas usam o seu preço médio. Ligue as cotações para comparar com o preço de hoje."
        />
      )}

      <div className="flex flex-col gap-3">
        <div className="flex flex-wrap items-center gap-3">
          <Segmented
            label="Base do rendimento"
            value={basis}
            onChange={setBasis}
            options={BASES.map((value) => ({ value, label: BASIS_LABEL[value] }))}
          />
          <MoneyFilter view={view} />
        </div>
        <p className="text-muted text-sm">{basisExplanation(basis, report.month)}</p>
      </div>

      <Summary assets={inCurrency} basis={basis} currency={currency} hidden={hidden} />

      {all && (
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <span className="text-muted">Aporte em</span>
          <CurrencySwitch
            options={["BRL", "USD"]}
            value={planCurrency}
            onChange={setPlanCurrency}
            tone="surface"
          />
        </div>
      )}
      <ContributionPlanCard key={`plano-${planIn}`} currency={planIn} hidden={hidden} />

      <ContributionCard
        key={planIn}
        assets={filterAssets(assets, { currency: planIn, assetClass: null })}
        basis={basis}
        currency={planIn}
        hidden={hidden}
      />

      <section aria-labelledby="ativos-metas" className="flex flex-col gap-4">
        <h2 id="ativos-metas" className="font-display text-xl font-semibold">
          Por ativo
        </h2>
        <div className="flex flex-wrap items-center gap-2">
          <div role="group" aria-label="Classe" className="flex flex-wrap gap-2">
            <Chip pressed={chosenClass === null} onClick={() => setAssetClass(null)}>
              Todas <span className="font-normal">{inCurrency.length}</span>
            </Chip>
            {counts.map(({ key, name, count }) => (
              <Chip key={key} pressed={chosenClass === key} onClick={() => setAssetClass(key)}>
                {name} <span className="font-normal">{count}</span>
              </Chip>
            ))}
          </div>
          <select
            aria-label="Ordenar por"
            value={sort}
            onChange={(event) => setSort(event.target.value as MagicSort)}
            className={`${FIELD} w-full sm:ml-auto sm:w-auto`}
          >
            {(Object.keys(MAGIC_SORT_LABEL) as MagicSort[]).map((key) => (
              <option key={key} value={key}>
                {MAGIC_SORT_LABEL[key]}
              </option>
            ))}
          </select>
        </div>

        <div className="flex min-h-10 flex-wrap items-center gap-3 text-sm">
          <label className="flex items-center gap-2 py-1.5">
            <input
              type="checkbox"
              checked={rows.length > 0 && marked.length === rows.length}
              onChange={toggleAll}
              className="accent-brand size-4"
            />
            Marcar todos os {rows.length}
          </label>
          {marked.length > 0 && (
            <>
              <button type="button" onClick={() => setEditing(marked)} className={PRIMARY}>
                Definir meta para {marked.length} {marked.length === 1 ? "ativo" : "ativos"}
              </button>
              <button type="button" onClick={() => setSelected(new Set())} className={SECONDARY}>
                Limpar marcação
              </button>
            </>
          )}
        </div>

        <AssetList
          assets={rows}
          basis={basis}
          hidden={hidden}
          selected={selected}
          onToggle={toggle}
          onGoal={(ticker) => setEditing([ticker])}
          onDetail={setDetail}
        />
      </section>

      <Modal
        open={editing !== null}
        onClose={() => setEditing(null)}
        title={editing?.length === 1 ? `Meta de ${editing[0]}` : "Meta para vários ativos"}
      >
        {editing && (
          <RevealGate hidden={hidden}>
            <GoalForm
              assets={editing.flatMap((ticker) => find(ticker) ?? [])}
              currency={sameCurrency(editing.flatMap((ticker) => find(ticker) ?? []))}
              onDone={saved}
            />
          </RevealGate>
        )}
      </Modal>
      <Modal
        open={detailed !== undefined}
        onClose={() => setDetail(null)}
        title={detailed ? `${detailed.ticker}: mês a mês` : ""}
        wide
      >
        {detailed && <MonthDetail asset={detailed} hidden={hidden} />}
      </Modal>
    </div>
  );
}

/** A moeda dos ativos marcados, ou `null` quando há das duas. */
function sameCurrency(assets: MagicAsset[]): CurrencyCode | null {
  const found = new Set(assets.map((a) => a.currency));
  return found.size === 1 ? assets[0].currency : null;
}

function Summary({
  assets,
  basis,
  currency,
  hidden,
}: {
  assets: MagicAsset[];
  basis: MagicBasisKey;
  currency: CurrencyCode;
  hidden: boolean;
}) {
  const magic = magicSummary(assets, basis);
  const goals = goalsSummary(assets);
  const money = (value: string) => formatMoney(value, currency, hidden);
  return (
    <dl className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
      <Kpi
        label="Já no número mágico"
        value={`${magic.reached} de ${magic.withNumber}`}
        note="ativos com rendimento nesta base"
        highlight
      />
      <Kpi
        label="Falta para todos chegarem"
        value={money(magic.missingCost)}
        note="comprando o que falta ao preço usado"
      />
      <Kpi
        label={basis === "last_payment" ? "Último rendimento somado" : "Rendimento médio por mês"}
        value={money(magic.income)}
        note="com as cotas que você tem hoje"
      />
      <Kpi
        label="Metas alcançadas"
        value={goals.total === 0 ? "Nenhuma meta" : `${goals.done} de ${goals.total}`}
        note={
          goals.total === 0
            ? "marque ativos abaixo para criar"
            : `faltam ${money(goals.missingCost)} nas etapas atuais`
        }
      />
    </dl>
  );
}

function Kpi({
  label,
  value,
  note,
  highlight = false,
}: {
  label: string;
  value: string;
  note: string;
  highlight?: boolean;
}) {
  const soft = highlight ? "text-on-panel-muted" : "text-muted";
  return (
    <div
      className={`flex flex-col gap-1 rounded-2xl p-4 sm:p-5 ${highlight ? "bg-panel text-on-panel" : "bg-surface"}`}
    >
      <dt className={`text-sm ${soft}`}>{label}</dt>
      <dd className="font-display text-2xl font-semibold tabular-nums">{value}</dd>
      <dd className={`text-xs ${soft}`}>{note}</dd>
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

function Skeleton() {
  return (
    <div role="status" className="flex animate-pulse flex-col gap-4">
      <span className="sr-only">Carregando as metas…</span>
      <div className="bg-surface h-12 rounded-2xl" />
      <div className="bg-surface h-28 rounded-2xl" />
      <div className="bg-surface h-72 rounded-2xl" />
    </div>
  );
}
