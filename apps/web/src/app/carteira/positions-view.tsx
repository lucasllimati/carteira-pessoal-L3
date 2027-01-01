"use client";

import Link from "next/link";
import { useMoneyView } from "@/components/use-money-view";
import { MoneyFilter } from "@/components/currency-switch";
import { TableDownload } from "@/components/table-download";
import { POSITION_COLUMNS } from "@/lib/screen-tables";
import { portfolioInReais } from "@/lib/in-reais";
import { useState } from "react";

import { filterWatched, loadFullList, saveFullList } from "@/lib/class-boxes";
import { CeilingForm } from "@/components/ceiling-form";
import { ClassAllocation } from "@/components/class-allocation";
import { EmptyScreen, SignedMoney } from "@/components/finance";
import { Modal } from "@/components/modal";
import { PendingCostNote } from "@/components/pending-cost-note";
import { SaleSimulator } from "@/components/sale-simulator";
import { Fold } from "@/components/fold";
import { PhoneFold } from "@/components/phone-fold";
import { usePortfolio } from "@/components/portfolio-provider";
import { RegionTargetCard } from "@/components/region-target-card";
import { PortfolioUnavailable } from "@/components/service-status";
import { TickerTargetsForm } from "@/components/ticker-targets-form";
import type { ClassSlice, CurrencySummary, Portfolio, Position } from "@/lib/api";
import { type ClassKey, type Classed, classKey, classNameOf } from "@/lib/class-key";
import { formatHundredths } from "@/lib/classes";
import type { CurrencyCode } from "@/lib/format";
import { formatMoney } from "@/lib/format";
import { count } from "@/lib/plural";
import type { SortKey } from "@/lib/positions";
import {
  SORT_LABEL,
  classCounts,
  filterPositions,
  positionTotals,
  sortPositions,
} from "@/lib/positions";
import { tickerTargetsSum } from "@/lib/rebalance";

import { BalanceCards, BalanceTable, ClassSelect } from "./balance-view";
import { ClassBoxes } from "./class-boxes";
import { IssuesCard } from "./issues-card";
import { RightsSection } from "./rights-section";
import { SalesSection } from "./sales-section";
import { UnsoldCard } from "./unsold-card";
import { useWatched } from "./use-watched";
import { WatchModal } from "@/components/watch-form";
import { WhatIfButton } from "@/components/what-if-modal";
import { LoadError } from "@/components/load-error";
import { BTN_LINK, BTN_SECONDARY } from "@/components/ui";
import { Segmented } from "@/components/segmented";

const SECONDARY = BTN_SECONDARY;
const FIELD =
  "border-line bg-bg focus-visible:outline-brand rounded-full border px-3.5 py-1.5 text-sm focus-visible:outline-2";

type View = "result" | "balance";

export function PositionsView() {
  const { data, hidden, offline, status, activePortfolio, session } = usePortfolio();
  const email = session.kind === "signed-in" ? session.account.email : "";
  const [fullChoice, setFullChoice] = useState<boolean | null>(null);
  const full = fullChoice ?? loadFullList(email);
  const [view, setView] = useState<View>("result");
  const [assetClass, setAssetClass] = useState<ClassKey | null>(null);
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState<SortKey>("value");
  const [adjusting, setAdjusting] = useState<Position | null>(null);
  const [targetsFor, setTargetsFor] = useState<{ of: Classed; currency: CurrencyCode } | null>(
    null,
  );
  const [selling, setSelling] = useState(false);
  const currencies = [...new Set((data?.positions ?? []).map((p) => p.currency))].sort();
  const money = useMoneyView(currencies);
  const follow = useWatched(data?.positions ?? null, data?.quotes_requested ?? false);
  // O código aberto na janela, ou "new": a linha relida depois de trocar a classe vale aqui.
  const [watching, setWatching] = useState<string | null>(null);
  const opened = follow.items.find((item) => item.ticker === watching) ?? null;
  const watchModal = (
    <WatchModal
      open={watching === "new" || opened !== null}
      editing={opened}
      onClose={() => setWatching(null)}
      onSaved={follow.reload}
    >
      {opened && (
        <div className="border-line flex flex-wrap items-center justify-between gap-3 border-t pt-4 text-sm">
          <span className="flex items-center gap-2 font-medium">
            <span aria-hidden="true">Classe</span>
            <ClassSelect position={opened} onChanged={follow.reload} />
          </span>
          <Link
            href={`/ativo?codigo=${encodeURIComponent(opened.ticker)}#cadastro`}
            className={BTN_LINK}
          >
            Setor, segmento e gestora
          </Link>
        </div>
      )}
    </WatchModal>
  );
  const watchedBoxes = {
    watchedLoading: follow.loading,
    onEditWatched: (item: { ticker: string }) => setWatching(item.ticker),
  };
  /** Os botões e a caixa de quem ainda não tem nada aberto. */
  const onlyWatched = (classes: ClassSlice[]) =>
    data && (
      <section aria-labelledby="ativos" className="flex flex-col gap-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 id="ativos" className="font-display text-xl font-semibold">
            Ativos que você acompanha
          </h2>
          <WatchButtons
            items={follow.items}
            positions={[]}
            classes={classes}
            currency="BRL"
            hidden={hidden}
            onNew={() => setWatching("new")}
          />
        </div>
        <WatchProblems follow={follow} />
        {follow.items.length === 0 ? (
          <p className="text-muted text-sm">
            Siga um ativo antes de comprar: preço, desempenho e proventos, sem entrar nas somas.
          </p>
        ) : (
          <ClassBoxes
            groups={(["BRL", "USD"] as const)
              .filter((c) => follow.items.some((item) => item.currency === c))
              .map((c) => ({ currency: c, positions: [], netWorth: null }))}
            watched={follow.watched}
            {...watchedBoxes}
            holdings={[]}
            classes={[]}
            assetClass={null}
            search=""
            showMarket={data.quotes_requested}
            hidden={hidden}
            email={email}
            custom={data.custom_classes}
          />
        )}
        {watchModal}
      </section>
    );
  if (!data && offline) return <PortfolioUnavailable />;
  if (!data && status.kind === "loading") return <PositionsSkeleton />;
  if (!data || (data.positions.length === 0 && data.realized.length === 0)) {
    return (
      <div className="flex flex-col gap-6">
        <h1 className="sr-only">Posições</h1>
        <EmptyScreen title="Suas posições aparecem aqui">
          Cada ativo da bolsa com quantidade, preço médio, valor, proventos e quanto pesa na
          carteira. Envie o extrato da B3 ou lance a primeira compra.
        </EmptyScreen>
        {data && onlyWatched(data.classes.filter((c) => c.currency === "BRL"))}
      </div>
    );
  }

  const { all, currency, rate } = money;
  const shownCurrencies = all ? currencies : [currency];
  const custom = data.custom_classes ?? [];
  // A mesma classe nas duas moedas (ETFs, por exemplo) é um botão só.
  const owned = mergeCounts(shownCurrencies.map((c) => classCounts(data.positions, c, custom)));
  // Acompanhado de uma moeda que a pessoa ainda não tem aparece sempre: não há filtro para ela.
  const watchedIn = (["BRL", "USD"] as const).filter(
    (c) => shownCurrencies.includes(c) || !currencies.includes(c),
  );
  const filters = { currencies: watchedIn, assetClass: null, search: "" };
  const followed = view === "result" ? filterWatched(follow.watched, filters) : [];
  const counts = [
    ...owned,
    ...[...new Map(followed.map(({ item }) => [classKey(item), item]))]
      .filter(([key]) => !owned.some((c) => classKey(c.of) === key))
      .map(([, of]) => ({ of: of as Classed, count: 0 })),
  ];
  const chosen = counts.find((c) => classKey(c.of) === assetClass)?.of ?? null;
  const selected = chosen && classKey(chosen);
  const inCurrency = data.positions.filter((p) => all || p.currency === currency);
  // Uma parte por moeda: as metas e os pesos são de cada uma; só os totais somam em reais.
  const blocks = shownCurrencies
    .map((c) => ({
      currency: c,
      rows: sortPositions(
        filterPositions(data.positions, { currency: c, assetClass: selected, search }),
        sort,
      ),
    }))
    .filter((block) => block.rows.length > 0);
  const rows = blocks.flatMap((block) => block.rows);
  const watchedRows = filterWatched(followed, { ...filters, assetClass: selected, search });
  const inReais = rate === null ? null : portfolioInReais(data, rate);
  const listed = new Set(rows.map((p) => p.ticker));
  const summary = (inReais ?? data).summary.find((s) => s.currency === currency);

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
              <Link
                href="/conferir-posicao"
                className="text-brand text-sm font-medium underline-offset-4 hover:underline"
              >
                Conferir com a B3
              </Link>
              <MoneyFilter view={money} />
              <ViewSwitch value={view} onChange={setView} />
              {/* Só o celular tem as duas listas; em telas largas há a tabela. */}
              {view === "result" && (
                <div className="md:hidden">
                  <Segmented
                    label="Tamanho da lista"
                    value={full ? "completa" : "resumida"}
                    onChange={(next) => {
                      setFullChoice(next === "completa");
                      saveFullList(email, next === "completa");
                    }}
                    options={LIST_SIZES}
                  />
                </div>
              )}
              <button type="button" onClick={() => setSelling(true)} className={SECONDARY}>
                E se eu vender?
              </button>
              <WatchButtons
                items={follow.items}
                positions={(inReais ?? data).positions.filter((p) => p.currency === currency)}
                classes={(inReais ?? data).classes.filter((c) => c.currency === currency)}
                currency={currency}
                hidden={hidden}
                onNew={() => setWatching("new")}
              />
              <TableDownload
                hidden={hidden}
                screen="posicoes"
                what="as posições"
                columns={POSITION_COLUMNS}
                rows={rows}
              />
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div role="group" aria-label="Classe" className="flex flex-wrap gap-2">
              <Chip pressed={selected === null} onClick={() => setAssetClass(null)}>
                Todas <span className="font-normal">{inCurrency.length}</span>
              </Chip>
              {counts.map(({ of, count: total }) => (
                <Chip
                  key={classKey(of)}
                  pressed={selected === classKey(of)}
                  onClick={() => setAssetClass(classKey(of))}
                >
                  {classNameOf(of)}
                  {total > 0 && <span className="font-normal"> {total}</span>}
                </Chip>
              ))}
            </div>
            <div className="flex w-full flex-wrap items-center gap-2 sm:ml-auto sm:w-auto">
              <input
                type="search"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="Código ou nome"
                aria-label="Buscar código ou nome"
                className={`${FIELD} min-w-40 flex-1 sm:w-40 sm:flex-none`}
              />
              {view === "balance" && (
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
              )}
            </div>
          </div>

          {rows.length > 0 && (
            <Totals
              rows={inReais ? inReais.positions.filter((p) => listed.has(p.ticker)) : rows}
              currency={currency}
              hidden={hidden}
              showResult={data.quotes_requested}
              filtered={rows.length < inCurrency.length}
              whole={summary}
            />
          )}

          <WatchProblems follow={follow} />

          {rows.length === 0 && watchedRows.length === 0 ? (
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
            <ClassBoxes
              // Outra moeda tem outros gráficos: a tela recomeça.
              key={money.value}
              groups={(["BRL", "USD"] as const)
                .map((c) => ({
                  currency: c,
                  positions: blocks.find((block) => block.currency === c)?.rows ?? [],
                  netWorth: netWorthIn(data, c),
                }))
                .filter(
                  (group) =>
                    group.positions.length > 0 ||
                    watchedRows.some(({ item }) => item.currency === group.currency),
                )}
              watched={watchedRows}
              {...watchedBoxes}
              rate={rate}
              whole={all ? (summary?.net_worth ?? null) : null}
              holdings={data.holdings}
              classes={data.classes}
              assetClass={selected}
              search={search}
              showMarket={data.quotes_requested}
              hidden={hidden}
              email={email}
              custom={custom}
              full={full}
            />
          ) : (
            blocks.map((block, index) => (
              <BalanceBlock
                key={block.currency}
                data={data}
                rows={block.rows}
                currency={block.currency}
                titled={all}
                first={index === 0}
                chosen={chosen}
                hidden={hidden}
                onAdjust={setAdjusting}
                onTargets={(of) => setTargetsFor({ of, currency: block.currency })}
              />
            ))
          )}
          {view === "result" && data.quotes_requested && summary?.total_return && (
            <p className="text-muted text-sm">
              Resultado com proventos de toda a carteira
              {all ? ", somada em reais" : currency === "BRL" ? " em reais" : " em dólares"}:{" "}
              <SignedMoney amount={summary.total_return} currency={currency} hidden={hidden} />.
              {shownCurrencies.map((c) => (
                <PendingCostNote key={c} positions={data.positions} currency={c} />
              ))}
            </p>
          )}
        </section>
      )}

      {data.positions.length === 0
        ? onlyWatched(data.classes.filter((c) => c.currency === "BRL"))
        : watchModal}

      <PhoneFold title="Alocação" hint="Por classe e por região, com as metas">
        <div className="flex flex-col gap-8 md:contents">
          <ClassAllocation
            slices={data.classes}
            hidden={hidden}
            custom={custom}
            currency={all ? null : currency}
            whole={all ? inReais?.classes : undefined}
          />
          <RegionTargetCard
            key={activePortfolio?.id}
            positions={data.positions}
            holdings={data.holdings}
            hidden={hidden}
          />
        </div>
      </PhoneFold>
      {data.realized.length > 0 && (
        <Fold
          id="vendas"
          title="Vendas"
          hint={`${count(data.realized.length, "venda")}: resultado, custos e por ano`}
        >
          <SalesSection sales={data.realized} costs={data.trading_costs} hidden={hidden} />
        </Fold>
      )}
      {data.realized.some((sale) => !sale.day_trade) && (
        <Fold
          id="nao-vendido"
          title="E se eu não tivesse vendido?"
          hint="Cada venda contra o valor de hoje"
        >
          <UnsoldCard hidden={hidden} />
        </Fold>
      )}
      <RightsSection key={activePortfolio?.id} hidden={hidden} />
      <p className="text-muted text-xs">
        Preço médio inclui os custos informados. Variação considera só a cotação; Rentabilidade soma
        os proventos recebidos do ativo em todo o histórico. Preço teto e peso-alvo são seus
        critérios: o plano de aporte usa os dois. A classe de cada ativo é sugerida pelo código;
        troque se não estiver certa. Valores de apoio: confira com um contador antes de declarar.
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
        <SaleSimulator
          positions={data.positions}
          summary={data.summary}
          currency={currency}
          hidden={hidden}
        />
      </Modal>
      <Modal
        open={targetsFor !== null}
        onClose={() => setTargetsFor(null)}
        title={targetsFor ? `Peso-alvo dos ativos em ${classNameOf(targetsFor.of)}` : "Peso-alvo"}
      >
        {targetsFor && (
          <TickerTargetsForm
            key={`${targetsFor.currency}-${classKey(targetsFor.of)}`}
            currency={targetsFor.currency}
            assetClass={targetsFor.of.asset_class}
            customClass={targetsFor.of.custom_class}
            positions={data.positions}
            targets={data.ticker_targets}
            onSaved={() => setTargetsFor(null)}
          />
        )}
      </Modal>
    </div>
  );
}

/** "Ver na minha carteira" (com algum acompanhado) e "Acompanhar um ativo". */
function WatchButtons({
  items,
  onNew,
  ...rest
}: Omit<React.ComponentProps<typeof WhatIfButton>, "watch"> & {
  items: React.ComponentProps<typeof WhatIfButton>["watch"];
  onNew: () => void;
}) {
  return (
    <>
      <WhatIfButton watch={items} {...rest} />
      <button type="button" onClick={onNew} className={SECONDARY}>
        Acompanhar um ativo
      </button>
    </>
  );
}

/** Os acompanhados vêm à parte da carteira: se falharem, o resto da tela continua. */
function WatchProblems({ follow }: { follow: ReturnType<typeof useWatched> }) {
  return (
    <>
      {follow.error && (
        <LoadError
          message={`Os ativos acompanhados não carregaram. ${follow.error}`}
          onRetry={follow.reload}
        />
      )}
      {follow.sidesFailed && (
        <LoadError
          message="O desempenho dos acompanhados não carregou agora."
          onRetry={follow.sidesFailed}
        />
      )}
    </>
  );
}

/** As classes das moedas numa lista só, somando os ativos da classe que está nas duas. */
function mergeCounts(lists: { of: Classed; count: number }[][]) {
  const merged = new Map<ClassKey, { of: Classed; count: number }>();
  for (const { of, count } of lists.flat()) {
    const same = merged.get(classKey(of));
    merged.set(classKey(of), { of, count: count + (same?.count ?? 0) });
  }
  return [...merged.values()];
}

const netWorthIn = (data: Portfolio, currency: CurrencyCode) =>
  data.summary.find((s) => s.currency === currency)?.net_worth ?? null;

/** O balanceamento de uma moeda: as metas são de cada uma e não se somam. */
function BalanceBlock({
  data,
  rows,
  currency,
  titled,
  first,
  chosen,
  hidden,
  onAdjust,
  onTargets,
}: {
  data: Portfolio;
  rows: Position[];
  currency: CurrencyCode;
  /** Com as duas moedas na tela, cada parte diz qual é a sua. */
  titled: boolean;
  first: boolean;
  chosen: Classed | null;
  hidden: boolean;
  onAdjust: (position: Position) => void;
  onTargets: (of: Classed) => void;
}) {
  const id = `ativos-${currency}`;
  const selected = chosen && classKey(chosen);
  const targetsSum = selected ? tickerTargetsSum(data.ticker_targets, currency, selected) : null;
  return (
    <section aria-labelledby={titled ? id : undefined} className="flex flex-col gap-4">
      {titled && (
        <h3 id={id} className="font-display flex items-baseline gap-2 text-lg font-semibold">
          {currency === "BRL" ? "Em reais" : "Em dólares"}
          <span className="text-muted font-sans text-sm font-normal">{rows.length}</span>
        </h3>
      )}
      {chosen ? (
        <div className="flex flex-wrap items-center justify-between gap-3">
          {targetsSum !== null && targetsSum !== 10000 ? (
            <p className="bg-warn-bg text-warn-ink rounded-2xl px-3 py-2 text-sm">
              Os pesos-alvo dos ativos de {classNameOf(chosen)} somam {formatHundredths(targetsSum)}
              % (um ativo mudou de classe?). Até você ajustar, cada um vale na proporção da soma.
            </p>
          ) : (
            <span />
          )}
          <button type="button" onClick={() => onTargets(chosen)} className={SECONDARY}>
            {targetsSum !== null ? "Ajustar" : "Definir"} o peso-alvo dos ativos de{" "}
            {classNameOf(chosen)}
          </button>
        </div>
      ) : (
        first && (
          <p className="text-muted text-sm">
            Escolha uma classe acima para definir o peso-alvo dos ativos dela.
          </p>
        )
      )}
      <BalanceCards
        positions={rows}
        hidden={hidden}
        labelledBy={titled ? id : "ativos"}
        onAdjust={onAdjust}
        showClass={selected === null}
      />
      <BalanceTable
        positions={rows}
        hidden={hidden}
        labelledBy={titled ? id : "ativos"}
        onAdjust={onAdjust}
        showClass={selected === null}
      />
    </section>
  );
}

/** Totais do que a lista mostra (segue o filtro de classe e a busca). */
function Totals({
  rows,
  currency,
  hidden,
  showResult,
  filtered,
  whole,
}: {
  rows: Position[];
  currency: CurrencyCode;
  hidden: boolean;
  showResult: boolean;
  filtered: boolean;
  /** O resumo da carteira na mesma moeda: vale quando a lista está inteira. */
  whole?: CurrencySummary;
}) {
  const totals = positionTotals(rows, filtered ? undefined : whole);
  return (
    <div className="flex flex-col gap-2">
      <dl className="bg-surface grid grid-cols-2 gap-4 rounded-2xl p-4 sm:grid-cols-[repeat(auto-fit,minmax(10rem,1fr))]">
        <div>
          <dt className="text-muted text-sm">Valor atual</dt>
          <dd className="text-lg font-semibold tabular-nums">
            {formatMoney(totals.value, currency, hidden)}
          </dd>
        </div>
        <div>
          <dt className="text-muted text-sm">Valor aplicado (custo)</dt>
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
  { value: "result", label: "Por classe" },
  { value: "balance", label: "Balanceamento" },
];

const LIST_SIZES = [
  { value: "resumida", label: "Resumida" },
  { value: "completa", label: "Completa" },
] as const;

/** Troca entre as caixas por classe e o balanceamento (meta e preço teto). */
function ViewSwitch({ value, onChange }: { value: View; onChange: (view: View) => void }) {
  return <Segmented label="Visão das posições" value={value} onChange={onChange} options={VIEWS} />;
}
