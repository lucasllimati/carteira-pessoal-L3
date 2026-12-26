"use client";

import { type ReactNode, useCallback, useMemo, useState } from "react";

import { SignedPercent } from "@/components/finance";
import { Modal } from "@/components/modal";
import { BTN_LINK, ROW_ACTION } from "@/components/ui";
import { useConcentrationLimits } from "@/components/use-concentration-limits";
import { useResource } from "@/components/use-resource";
import { compareDecimal } from "@/lib/analysis";
import * as api from "@/lib/api";
import type { AssetPriceTrend, ClassSlice, CustomClass, Holding, Position } from "@/lib/api";
import {
  type ClassBox,
  classBoxes,
  loadClassOrder,
  loadClosedClasses,
  loadFullList,
  moveClass,
  saveClassOrder,
  saveClosedClasses,
  saveFullList,
  sortedClasses,
  weightLabel,
} from "@/lib/class-boxes";
import type { ClassKey } from "@/lib/class-key";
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

/** Variações e pontos do gráfico pequeno, só com as cotações ligadas. */
function usePriceTrends(currency: CurrencyCode, days: TrendDays, quotes: boolean) {
  const load = useCallback(
    (): Promise<api.PriceTrends> =>
      quotes
        ? whenFree(() => api.getPriceTrends(currency, days))
        : Promise.resolve({ currency, quotes_requested: false, days, items: [] }),
    [currency, days, quotes],
  );
  const { state } = useResource(load);
  // O recurso guarda a resposta anterior até a nova chegar: nunca mostra a de outra moeda.
  const data = state.kind === "ready" && state.data.currency === currency ? state.data : null;
  const trends = useMemo(
    () => new Map<string, AssetPriceTrend>((data?.items ?? []).map((i) => [i.ticker, i])),
    [data],
  );
  return { trends, drawn: data?.days ?? days, failed: state.kind === "error" };
}

/** Valor patrimonial dos FIIs da lista. Falhou ou não há: a linha do P/VP só não aparece. */
function useBookValues(positions: Position[], quotes: boolean) {
  const asked = quotes ? fundTickers(positions).join(",") : "";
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

/**
 * Posições por classe: uma caixa por classe, que se arrasta pelo cabeçalho (ou anda com as
 * setas) e guarda a ordem neste navegador; dentro dela, a lista ordena por qualquer coluna.
 * O cabeçalho traz os totais da classe, e a lista recolhe (também lembrado no navegador).
 */
export function ClassBoxes({
  tips = true,
  disclaimer = true,
  positions,
  holdings,
  classes,
  currency,
  assetClass,
  search,
  netWorth,
  showMarket,
  hidden,
  email,
  custom = [],
}: {
  /** Só a primeira parte da tela explica como arrastar e ordenar. */
  tips?: boolean;
  /** O aviso do "Comprar?" sai uma vez, embaixo da última parte. */
  disclaimer?: boolean;
  /** Já filtradas (moeda, classe e busca). */
  positions: Position[];
  holdings: Holding[];
  classes: ClassSlice[];
  currency: CurrencyCode;
  assetClass: ClassKey | null;
  search: string;
  netWorth: string | null;
  showMarket: boolean;
  hidden: boolean;
  email: string;
  /** Classes criadas pela pessoa. */
  custom?: CustomClass[];
}) {
  const [order, setOrder] = useState(() => loadClassOrder(email, currency, custom));
  const [closed, setClosed] = useState(() => loadClosedClasses(email, currency, custom));
  const [full, setFull] = useState(() => loadFullList(email));
  const searching = search.trim() !== "";
  const [days, setDays] = useState<TrendDays>(DEFAULT_TREND);
  const [dragging, setDragging] = useState<ClassKey | null>(null);
  const [showing, setShowing] = useState<Position | null>(null);
  const [moved, setMoved] = useState("");
  const limits = useConcentrationLimits();
  const { trends, drawn, failed } = usePriceTrends(currency, days, showMarket);
  const books = useBookValues(positions, showMarket);
  const boxes = classBoxes({
    positions,
    holdings,
    currency,
    netWorth,
    order,
    assetClass,
    search,
    classes,
    limits,
    trends,
    custom,
  });

  function place(source: ClassKey, target: ClassKey) {
    const next = moveClass(sortedClasses(currency, order, custom), source, target);
    setOrder(next);
    saveClassOrder(email, currency, next);
    setMoved(
      `${boxes.find((box) => box.assetClass === source)?.name ?? "A classe"} mudou de lugar.`,
    );
  }

  function close(next: ClassKey[]) {
    setClosed(next);
    saveClosedClasses(email, currency, next);
  }
  const shown = boxes.map((box) => box.assetClass);
  const allClosed = shown.every((value) => closed.includes(value));

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        {!searching && shown.length > 1 && (
          <button
            type="button"
            onClick={() =>
              // As classes fora do filtro atual ficam como estavam.
              close([
                ...closed.filter((value) => !shown.includes(value)),
                ...(allClosed ? [] : shown),
              ])
            }
            className={BTN_LINK}
          >
            {allClosed ? "Abrir todas" : "Recolher todas"}
          </button>
        )}
        <p className={tips ? "text-muted hidden flex-1 text-sm md:block" : "hidden"}>
          Arraste uma caixa pelo título, ou use as setas, para mudar a ordem.
          <span className="hidden md:inline">
            {" "}
            Clique no nome de uma coluna para ordenar por ela.
          </span>
        </p>
        {/* Só o celular tem as duas listas; em telas largas há a tabela. */}
        <div className="md:hidden">
          <Segmented
            label="Tamanho da lista"
            value={full ? "completa" : "resumida"}
            onChange={(next) => {
              setFull(next === "completa");
              saveFullList(email, next === "completa");
            }}
            options={[
              { value: "resumida", label: "Resumida" },
              { value: "completa", label: "Completa" },
            ]}
          />
        </div>
        {showMarket && (
          <Segmented
            label="Período do gráfico de preço"
            value={String(days)}
            onChange={(next) =>
              setDays(TREND_PERIODS.find((p) => String(p.days) === next)?.days ?? days)
            }
            options={TREND_PERIODS.map((p) => ({ value: String(p.days), label: p.label }))}
          />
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
        const open = searching || !closed.includes(box.assetClass);
        return (
          <section
            key={box.assetClass}
            aria-labelledby={`caixa-${currency}-${box.assetClass}`}
            onDragOver={(event) => {
              if (dragging !== null && dragging !== box.assetClass) event.preventDefault();
            }}
            onDrop={(event) => {
              event.preventDefault();
              if (dragging !== null) place(dragging, box.assetClass);
              setDragging(null);
            }}
            className={`bg-surface flex min-w-0 flex-col rounded-2xl ${
              dragging === box.assetClass ? "opacity-60" : ""
            }`}
          >
            <BoxHeader
              box={box}
              currency={currency}
              hidden={hidden}
              open={open}
              onToggle={
                searching
                  ? null
                  : () =>
                      close(
                        open
                          ? [...closed, box.assetClass]
                          : closed.filter((value) => value !== box.assetClass),
                      )
              }
              onDrag={setDragging}
              previous={boxes[index - 1]?.assetClass ?? null}
              next={boxes[index + 1]?.assetClass ?? null}
              onPlace={place}
            />
            <div id={`lista-${currency}-${box.assetClass}`} hidden={!open}>
              {open && box.rows.length > 0 && (
                <BoxPositions
                  box={box}
                  currency={currency}
                  days={drawn}
                  full={full}
                  showMarket={showMarket}
                  hidden={hidden}
                  onPrice={setShowing}
                  bookValues={books}
                />
              )}
              {open && box.holdings.length > 0 && (
                <HoldingRows holdings={box.holdings} netWorth={netWorth} hidden={hidden} />
              )}
            </div>
          </section>
        );
      })}
      {disclaimer && (
        <p className="text-muted text-xs">
          &quot;Comprar?&quot; usa só o seu peso-alvo, o preço teto e o limite por ativo. Não é
          recomendação de compra.
        </p>
      )}
      <Modal
        open={showing !== null}
        onClose={() => setShowing(null)}
        title={showing ? `Preço de ${showing.ticker}` : "Preço"}
      >
        {showing && (
          <PriceChanges
            position={showing}
            trend={trends.get(showing.ticker) ?? null}
            days={drawn}
          />
        )}
      </Modal>
    </div>
  );
}

/** Um número do cabeçalho, com a nota pequena embaixo. */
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
        {children}
        {note && <span className="text-muted block text-xs font-normal">{note}</span>}
      </dd>
    </div>
  );
}

function BoxHeader({
  box,
  currency,
  hidden,
  open,
  onToggle,
  onDrag,
  previous,
  next,
  onPlace,
}: {
  box: ClassBox;
  currency: CurrencyCode;
  hidden: boolean;
  open: boolean;
  /** `null` durante uma busca: as caixas ficam abertas para mostrar o que foi achado. */
  onToggle: (() => void) | null;
  onDrag: (assetClass: ClassKey | null) => void;
  previous: ClassKey | null;
  next: ClassKey | null;
  onPlace: (source: ClassKey, target: ClassKey) => void;
}) {
  const { name } = box;
  const { totals } = box;
  const money = (value: string) => formatMoney(value, currency, hidden);
  return (
    <header
      draggable
      onDragStart={(event) => {
        event.dataTransfer.effectAllowed = "move";
        event.dataTransfer.setData("text/plain", name);
        onDrag(box.assetClass);
      }}
      onDragEnd={() => onDrag(null)}
      className="flex cursor-grab flex-wrap items-center gap-x-6 gap-y-3 p-4 active:cursor-grabbing"
    >
      <div className="flex min-w-0 flex-1 items-center gap-3">
        <Grip />
        <span
          aria-hidden="true"
          className="h-8 w-1.5 shrink-0 rounded-full"
          style={{ background: box.color }}
        />
        <h3
          id={`caixa-${currency}-${box.assetClass}`}
          className="font-display text-lg font-semibold"
        >
          {name}
          {/* Com "Tudo", a mesma classe pode ter uma caixa em cada moeda. */}
          {currency === "USD" && <span className="sr-only"> em dólares</span>}
        </h3>
        <span className="text-muted text-sm sm:hidden">
          {count(box.rows.length + box.holdings.length, "ativo")}
        </span>
      </div>
      <dl className="order-last grid w-full grid-cols-2 gap-x-6 gap-y-3 text-sm sm:grid-cols-3 xl:order-none xl:flex xl:w-auto xl:items-start">
        <Total label="Ativos" className="hidden sm:block">
          {box.rows.length + box.holdings.length}
        </Total>
        <Total label="Valor total" note={<>aplicado {money(box.cost)}</>}>
          {money(box.value)}
        </Total>
        {totals.change !== null && (
          <Total
            label="Variação"
            hint="Valor de hoje contra o aplicado, sem os proventos"
            note={totals.day !== null && <>hoje {formatPercent(totals.day, hidden)}</>}
          >
            <SignedPercent value={totals.change} hidden={hidden} />
          </Total>
        )}
        {totals.returned !== null && (
          <Total
            label="Rentabilidade"
            hint="A variação somada aos proventos recebidos e ao rendimento da renda fixa"
            note={totals.left_out > 0 && `sem ${count(totals.left_out, "ativo")}`}
          >
            <SignedPercent value={totals.returned} hidden={hidden} />
          </Total>
        )}
        {totals.income !== "0.00" && (
          <Total label="Proventos" hint="Recebidos dos ativos desta classe que você tem hoje">
            {money(totals.income)}
          </Total>
        )}
        {box.weight !== null && (
          <Total
            label={`${weightLabel(currency)}${box.target === null ? "" : " / meta"}`}
            hint="Parte da classe no que você tem nesta moeda, com a renda fixa e sem a reserva"
            note={box.gap !== null && gapText(box.gap, money)}
          >
            {formatShare(box.weight, hidden)}
            {box.target !== null && (
              <span className="text-muted font-normal"> / {formatShare(box.target, hidden)}</span>
            )}
          </Total>
        )}
      </dl>
      <div className="flex shrink-0 gap-1">
        <button
          type="button"
          disabled={previous === null}
          onClick={() => previous !== null && onPlace(box.assetClass, previous)}
          aria-label={`Mover ${name} para cima`}
          className={ROW_ACTION}
        >
          ↑
        </button>
        <button
          type="button"
          disabled={next === null}
          onClick={() => next !== null && onPlace(box.assetClass, next)}
          aria-label={`Mover ${name} para baixo`}
          className={ROW_ACTION}
        >
          ↓
        </button>
        {onToggle && (
          <button
            type="button"
            aria-expanded={open}
            aria-controls={`lista-${currency}-${box.assetClass}`}
            aria-label={`Lista de ${name}`}
            onClick={onToggle}
            className={ROW_ACTION}
          >
            <svg
              aria-hidden="true"
              viewBox="0 0 16 16"
              className={`size-4 ${open ? "rotate-180" : ""}`}
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <path d="M4 6l4 4 4-4" />
            </svg>
          </button>
        )}
      </div>
    </header>
  );
}

function gapText(gap: string, money: (value: string) => string): string {
  if (compareDecimal(gap, "0") === 0) return "na meta";
  return isNegative(gap) ? `sobram ${money(gap.slice(1))}` : `faltam ${money(gap)}`;
}

/** Os pontinhos à esquerda: mostram por onde a caixa se arrasta. */
function Grip() {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 10 16"
      className="text-muted hidden h-4 w-2.5 shrink-0 sm:block"
      fill="currentColor"
    >
      {[3, 8, 13].flatMap((y) =>
        [2, 8].map((x) => <circle key={`${x}-${y}`} cx={x} cy={y} r="1.4" />),
      )}
    </svg>
  );
}
