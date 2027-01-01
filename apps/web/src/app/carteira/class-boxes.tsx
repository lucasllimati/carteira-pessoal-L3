"use client";

import { type ReactNode, useCallback, useEffect, useEffectEvent, useMemo, useState } from "react";

import { SignedPercent } from "@/components/finance";
import { Modal } from "@/components/modal";
import { ChevronRightIcon } from "@/components/icons";
import { Sparkline } from "@/components/sparkline";
import { BTN_LINK } from "@/components/ui";
import { useConcentrationLimits } from "@/components/use-concentration-limits";
import { useResource } from "@/components/use-resource";
import { compareDecimal } from "@/lib/analysis";
import * as api from "@/lib/api";
import type {
  AssetPriceTrend,
  ClassSlice,
  CustomClass,
  Holding,
  Position,
  WatchItem,
} from "@/lib/api";
import {
  boxPath,
  type ClassBox,
  classBoxes,
  loadBoxes,
  moveBox,
  orderBoxes,
  saveBoxes,
  type WatchedAsset,
  weightLabel,
} from "@/lib/class-boxes";
import type { ClassKey } from "@/lib/class-key";
import { convertMoney, percentOf } from "@/lib/decimal";
import type { CurrencyCode } from "@/lib/format";
import { formatMoney, formatPercent, formatShare, isNegative } from "@/lib/format";
import { bookValues, fundTickers } from "@/lib/fund-report";
import { count } from "@/lib/plural";
import { DEFAULT_TREND, TREND_PERIODS, type TrendDays } from "@/lib/price-trend";
import { whenFree } from "@/lib/when-free";

import { BoxPositions } from "./box-positions";
import { HoldingRows } from "./holding-rows";
import { PriceChanges } from "./price-changes";
import { Segmented } from "@/components/segmented";

type Trends = ReadonlyMap<string, AssetPriceTrend>;
const NO_TRENDS: Trends = new Map();

/** Variações e pontos do gráfico pequeno de cada moeda, só com as cotações ligadas. */
function usePriceTrends(currencies: readonly CurrencyCode[], days: TrendDays, quotes: boolean) {
  const asked = quotes ? currencies.join(",") : "";
  const load = useCallback(async () => {
    const lists: api.PriceTrends[] = [];
    // Uma moeda por vez: as leituras de preço dividem a mesma fila no servidor.
    for (const currency of asked === "" ? [] : (asked.split(",") as CurrencyCode[])) {
      lists.push(await whenFree(() => api.getPriceTrends(currency, days)));
    }
    return { days, lists };
  }, [asked, days]);
  const { state } = useResource(load);
  const data = state.kind === "ready" ? state.data : null;
  const trends = useMemo(
    () =>
      new Map<CurrencyCode, Trends>(
        (data?.lists ?? []).map((list) => [
          list.currency,
          new Map(list.items.map((item) => [item.ticker, item])),
        ]),
      ),
    [data],
  );
  return { trends, drawn: data?.days ?? days, failed: state.kind === "error" };
}

/** Valor patrimonial dos FIIs da lista. Falhou ou não há: a linha do P/VP só não aparece. */
function useBookValues(assets: Parameters<typeof fundTickers>[0], quotes: boolean) {
  const asked = quotes ? fundTickers(assets).join(",") : "";
  const load = useCallback(
    () =>
      asked
        ? whenFree(() => api.getFundReports(asked.split(",")))
        : Promise.resolve({ items: [] as api.FundReport[] }),
    [asked],
  );
  const { state } = useResource(load);
  return useMemo(() => bookValues(state.kind === "ready" ? state.data.items : []), [state]);
}

/** Os ativos de uma moeda, já filtrados, e o total dela (a base dos pesos e das metas). */
export type BoxGroup = { currency: CurrencyCode; positions: Position[]; netWorth: string | null };

/**
 * Posições por classe: uma caixa por classe, as duas moedas na mesma lista. O cabeçalho inteiro
 * abre e recolhe a caixa; os seis pontinhos mudam a ordem (arrastando com o mouse ou o dedo, ou
 * com as setas do teclado). Ordem e caixas recolhidas ficam neste navegador. Os acompanhados
 * entram na caixa da classe deles, em cinza, sem contar em nenhum total.
 */
export function ClassBoxes({
  full = false,
  groups,
  watched = [],
  watchedLoading = false,
  onEditWatched = () => undefined,
  rate = null,
  whole = null,
  holdings,
  classes,
  assetClass,
  search,
  showMarket,
  hidden,
  email,
  custom = [],
}: {
  /** No celular: cartões completos em vez de uma linha por ativo. */
  full?: boolean;
  groups: BoxGroup[];
  /** Os acompanhados, já filtrados. */
  watched?: readonly WatchedAsset[];
  watchedLoading?: boolean;
  onEditWatched?: (item: WatchItem) => void;
  /** Em "Tudo": reais por dólar. O cabeçalho sai em reais; dentro, cada ativo na sua moeda. */
  rate?: string | null;
  /** Em "Tudo": a carteira inteira em reais, base do peso de cada caixa. */
  whole?: string | null;
  holdings: Holding[];
  classes: ClassSlice[];
  assetClass: ClassKey | null;
  search: string;
  showMarket: boolean;
  hidden: boolean;
  email: string;
  /** Classes criadas pela pessoa. */
  custom?: CustomClass[];
}) {
  const [order, setOrder] = useState(() => loadBoxes(email, "order"));
  const [closed, setClosed] = useState(() => loadBoxes(email, "closed"));
  const searching = search.trim() !== "";
  const [days, setDays] = useState<TrendDays>(DEFAULT_TREND);
  const [dragging, setDragging] = useState<string | null>(null);
  const [showing, setShowing] = useState<Position | null>(null);
  const [moved, setMoved] = useState("");
  const limits = useConcentrationLimits();
  const currencies = groups.filter((g) => g.positions.length > 0).map((g) => g.currency);
  const { trends, drawn, failed } = usePriceTrends(currencies, days, showMarket);
  const year = usePriceTrends(currencies, 365, showMarket).trends;
  const positions = groups.flatMap((group) => group.positions);
  const books = useBookValues([...positions, ...watched.map(({ item }) => item)], showMarket);
  const boxes = orderBoxes(
    groups.flatMap((group) =>
      classBoxes({
        ...group,
        watched,
        holdings,
        assetClass,
        search,
        classes,
        limits,
        trends: trends.get(group.currency) ?? NO_TRENDS,
        custom,
      }),
    ),
    order,
  );
  const shown = boxes.map((box) => box.id);
  const allClosed = shown.every((id) => closed.includes(id));

  function place(source: string, target: string) {
    // As caixas fora do filtro atual continuam na ordem guardada.
    const next = moveBox([...order.filter((id) => !shown.includes(id)), ...shown], source, target);
    setOrder(next);
    saveBoxes(email, "order", next);
    const name = boxes.find((box) => box.id === source)?.name ?? "A classe";
    setMoved(`${name} foi para o lugar ${shown.indexOf(target) + 1} de ${shown.length}.`);
  }

  function close(next: string[]) {
    setClosed(next);
    saveBoxes(email, "closed", next);
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        {!searching && shown.length > 1 && (
          <button
            type="button"
            onClick={() =>
              // As classes fora do filtro atual ficam como estavam.
              close([...closed.filter((id) => !shown.includes(id)), ...(allClosed ? [] : shown)])
            }
            className={BTN_LINK}
          >
            {allClosed ? "Abrir todas" : "Recolher todas"}
          </button>
        )}
        {showMarket && !allClosed && (
          <div className="ml-auto">
            <Segmented
              label="Período do gráfico de preço de cada ativo"
              value={String(days)}
              onChange={(next) =>
                setDays(TREND_PERIODS.find((p) => String(p.days) === next)?.days ?? days)
              }
              options={TREND_PERIODS.map((p) => ({ value: String(p.days), label: p.label }))}
            />
          </div>
        )}
      </div>
      {failed && (
        <p role="status" className="text-muted text-sm">
          Os gráficos de preço não carregaram agora. O resto da lista está completo.
        </p>
      )}
      <p aria-live="polite" className="sr-only">
        {moved}
      </p>
      {boxes.map((box, index) => {
        const open = searching || !closed.includes(box.id);
        const own = groups.find((group) => group.currency === box.currency)?.netWorth ?? null;
        return (
          <section
            key={box.id}
            data-box={box.id}
            aria-label={box.currency === "USD" ? `${box.name} em dólares` : box.name}
            className={`bg-surface flex min-w-0 flex-col rounded-2xl ${
              dragging === box.id ? "ring-brand ring-2" : ""
            }`}
          >
            <BoxHeader
              box={box}
              rate={rate}
              whole={whole}
              path={boxPath(
                box.rows.map((row) => row.position),
                year.get(box.currency) ?? NO_TRENDS,
              )}
              showMarket={showMarket}
              hidden={hidden}
              open={open}
              onToggle={
                searching
                  ? null
                  : () => close(open ? [...closed, box.id] : closed.filter((id) => id !== box.id))
              }
              grip={
                shown.length > 1 && (
                  <Grip
                    name={box.name}
                    onHold={(held) => setDragging(held ? box.id : null)}
                    onOver={(target) => {
                      if (target !== box.id && shown.includes(target)) place(box.id, target);
                    }}
                    onStep={(step) => {
                      const target = boxes[index + step];
                      if (target) place(box.id, target.id);
                    }}
                  />
                )
              }
            />
            <div id={`lista-${box.id}`} hidden={!open}>
              {open && box.rows.length + box.watched.length > 0 && (
                <BoxPositions
                  box={box}
                  currency={box.currency}
                  days={drawn}
                  full={full}
                  showMarket={showMarket}
                  hidden={hidden}
                  onPrice={setShowing}
                  bookValues={books}
                  watchedLoading={watchedLoading}
                  onEditWatched={onEditWatched}
                />
              )}
              {open && box.holdings.length > 0 && (
                <HoldingRows holdings={box.holdings} netWorth={own} hidden={hidden} />
              )}
            </div>
          </section>
        );
      })}
      <p className="text-muted text-xs">
        &quot;Comprar?&quot; usa só o seu peso-alvo, o preço teto e o limite por ativo. Não é
        recomendação de compra.
        {showMarket && " A linha de cada caixa é o preço em 12 meses, com as cotas de hoje."}
      </p>
      <Modal
        open={showing !== null}
        onClose={() => setShowing(null)}
        title={showing ? `Preço de ${showing.ticker}` : "Preço"}
      >
        {showing && (
          <PriceChanges
            position={showing}
            trend={trends.get(showing.currency)?.get(showing.ticker) ?? null}
            days={drawn}
          />
        )}
      </Modal>
    </div>
  );
}

/** Um número do cabeçalho, com a nota pequena embaixo; sem o dado, um traço no lugar. */
function Total({
  label,
  hint,
  note,
  className = "",
  children,
}: {
  label: string;
  hint?: string;
  note?: ReactNode;
  className?: string;
  children: ReactNode;
}) {
  return (
    <div className={`min-w-0 xl:text-right ${className}`}>
      <dt className="text-muted text-xs" title={hint}>
        {label}
      </dt>
      <dd className="font-semibold whitespace-nowrap tabular-nums">
        {children ?? <span className="text-muted font-normal">—</span>}
        <span className="text-muted block min-h-4 truncate text-xs font-normal">{note}</span>
      </dd>
    </div>
  );
}

/** As mesmas colunas em toda caixa, para os números ficarem um embaixo do outro. */
function BoxHeader({
  box,
  rate,
  whole,
  path,
  showMarket,
  hidden,
  open,
  onToggle,
  grip,
}: {
  box: ClassBox;
  rate: string | null;
  whole: string | null;
  path: ReturnType<typeof boxPath>;
  showMarket: boolean;
  hidden: boolean;
  open: boolean;
  /** `null` durante uma busca: as caixas ficam abertas para mostrar o que foi achado. */
  onToggle: (() => void) | null;
  grip: ReactNode;
}) {
  const { name, totals } = box;
  const own = (value: string) => formatMoney(value, box.currency, hidden);
  const abroad = rate !== null && box.currency === "USD";
  const inView = (value: string) => (abroad ? convertMoney(value, rate) : value);
  const money = (value: string) =>
    formatMoney(inView(value), abroad ? "BRL" : box.currency, hidden);
  // Em "Tudo" o peso é sobre a carteira inteira; a meta continua sendo a da moeda dela.
  const weight = whole === null ? box.weight : percentOf(inView(box.value), whole, 2);
  const assets = box.rows.length + box.holdings.length;
  const followed =
    box.watched.length > 0 && count(box.watched.length, "acompanhado").replace(" ", "\u00a0");
  return (
    <header className="hover:bg-mist/40 relative grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-5 gap-y-3 rounded-2xl p-4 xl:grid-cols-[minmax(12rem,1fr)_auto_6rem_1.25rem]">
      <div className="flex min-w-0 items-center gap-3">
        {grip}
        <span
          aria-hidden="true"
          className="h-8 w-1.5 shrink-0 rounded-full"
          style={{ background: box.color }}
        />
        <div className="min-w-0">
          <h3 id={`caixa-${box.id}`} className="font-display text-lg leading-tight font-semibold">
            {onToggle ? (
              // O botão cobre o cabeçalho inteiro: clicar em qualquer ponto abre ou recolhe.
              <button
                type="button"
                aria-expanded={open}
                aria-controls={`lista-${box.id}`}
                onClick={onToggle}
                className="focus-visible:after:outline-brand text-left after:absolute after:inset-0 after:rounded-2xl focus-visible:outline-none focus-visible:after:outline-2"
              >
                {name}
              </button>
            ) : (
              name
            )}
          </h3>
          <p className="text-muted text-xs">
            {assets > 0 && count(assets, "ativo")}
            {assets > 0 &&
              box.currency === "USD" &&
              (rate === null ? " em dólares" : ` · ${own(box.value)}`)}
            {followed && (assets > 0 ? ` · ${followed}` : followed)}
          </p>
        </div>
      </div>
      {assets === 0 ? (
        <span className="max-xl:hidden" />
      ) : (
        <dl className="order-last col-span-2 grid grid-cols-2 gap-x-5 gap-y-2 text-sm sm:grid-cols-5 xl:order-none xl:col-span-1 xl:grid-cols-[8.5rem_6rem_6.5rem_7.5rem_9.5rem]">
          <Total label="Valor total" note={<>aplicado {money(box.cost)}</>}>
            {money(box.value)}
          </Total>
          <Total
            label="Variação"
            hint="Valor de hoje contra o aplicado, sem os proventos"
            note={totals.day !== null && <>hoje {formatPercent(totals.day, hidden)}</>}
          >
            {totals.change === null ? null : (
              <SignedPercent value={totals.change} hidden={hidden} />
            )}
          </Total>
          <Total
            label="Rentabilidade"
            hint="A variação somada aos proventos recebidos e ao rendimento da renda fixa"
            note={
              totals.returned !== null &&
              totals.left_out > 0 &&
              `sem ${count(totals.left_out, "ativo")}`
            }
          >
            {totals.returned === null ? null : (
              <SignedPercent value={totals.returned} hidden={hidden} />
            )}
          </Total>
          <Total
            label="Proventos"
            hint="Recebidos dos ativos desta classe que você tem hoje"
            className="max-sm:hidden"
          >
            {totals.income === "0.00" ? null : money(totals.income)}
          </Total>
          <Total
            label={whole === null ? weightLabel(box.currency) : "% da carteira"}
            hint="Parte da classe no que você tem, com a renda fixa e sem a reserva"
            note={
              box.target !== null && (
                <>
                  meta {formatShare(box.target, hidden)}
                  {whole !== null && (box.currency === "BRL" ? " dos reais" : " dos dólares")}
                </>
              )
            }
          >
            {weight === null ? null : formatShare(weight, hidden)}
          </Total>
        </dl>
      )}
      <span className="flex justify-end max-xl:hidden">
        {showMarket && path && (
          <Sparkline
            points={path.points}
            change={path.change}
            label={`Preço de ${name} em 12 meses, com as cotas de hoje`}
          />
        )}
      </span>
      {onToggle ? (
        <ChevronRightIcon
          className={`text-muted size-5 shrink-0 transition-transform motion-reduce:transition-none ${open ? "rotate-90" : ""}`}
        />
      ) : (
        <span />
      )}
      {open && box.gap !== null && (
        <p className="text-muted order-last col-span-full text-xs">{gapText(box.gap, own)}</p>
      )}
    </header>
  );
}

function gapText(gap: string, money: (value: string) => string): string {
  if (compareDecimal(gap, "0") === 0) return "A classe está na meta.";
  return isNegative(gap)
    ? `Sobram ${money(gap.slice(1))} para a classe voltar à meta.`
    : `Faltam ${money(gap)} para a classe chegar à meta.`;
}

/**
 * Os seis pontinhos: arraste com o mouse ou o dedo, ou use as setas do teclado. A caixa troca
 * de lugar assim que passa por cima da outra.
 */
function Grip({
  name,
  onHold,
  onOver,
  onStep,
}: {
  name: string;
  onHold: (held: boolean) => void;
  onOver: (target: string) => void;
  onStep: (step: 1 | -1) => void;
}) {
  const [held, setHeld] = useState(false);
  const over = useEffectEvent(onOver);
  const hold = useEffectEvent(onHold);

  // Na janela, e não no botão: trocar a caixa de lugar move o botão na página, e o navegador
  // soltaria o ponteiro no meio do arraste.
  useEffect(() => {
    if (!held) return;
    const stop = new AbortController();
    const { signal } = stop;
    let last: string | undefined;
    const release = () => setHeld(false);
    hold(true);
    window.addEventListener(
      "pointermove",
      (event) => {
        const under = document
          .elementFromPoint(event.clientX, event.clientY)
          ?.closest<HTMLElement>("[data-box]")?.dataset.box;
        // Só ao entrar noutra caixa: sobre uma mais alta, as duas ficariam trocando sem parar.
        if (under && under !== last) over(under);
        last = under;
      },
      { signal },
    );
    window.addEventListener("pointerup", release, { signal });
    window.addEventListener("pointercancel", release, { signal });
    return () => {
      stop.abort();
      hold(false);
    };
  }, [held]);

  return (
    <button
      type="button"
      aria-label={`Mudar ${name} de lugar (setas para cima e para baixo)`}
      title="Arraste para mudar a ordem"
      onPointerDown={() => setHeld(true)}
      onKeyDown={(event) => {
        if (event.key !== "ArrowUp" && event.key !== "ArrowDown") return;
        event.preventDefault();
        onStep(event.key === "ArrowUp" ? -1 : 1);
      }}
      className="text-muted hover:text-ink focus-visible:outline-brand relative z-10 -my-2 -ml-2 flex h-11 w-8 shrink-0 cursor-grab touch-none items-center justify-center rounded-lg focus-visible:outline-2 active:cursor-grabbing"
    >
      <svg aria-hidden="true" viewBox="0 0 10 16" className="h-4 w-2.5" fill="currentColor">
        {[3, 8, 13].flatMap((y) =>
          [2, 8].map((x) => <circle key={`${x}-${y}`} cx={x} cy={y} r="1.4" />),
        )}
      </svg>
    </button>
  );
}
