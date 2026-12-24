"use client";

import { useCallback, useMemo, useState } from "react";

import { Modal } from "@/components/modal";
import { ROW_ACTION } from "@/components/ui";
import { useConcentrationLimits } from "@/components/use-concentration-limits";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import type { AssetClass, AssetPriceTrend, ClassSlice, Holding, Position } from "@/lib/api";
import {
  type ClassBox,
  classBoxes,
  loadClassOrder,
  moveClass,
  saveClassOrder,
  sortedClasses,
} from "@/lib/class-boxes";
import { CLASS_COLOR, CLASS_LABEL } from "@/lib/classes";
import type { CurrencyCode } from "@/lib/format";
import { formatMoney, formatShare } from "@/lib/format";
import { bookValues, fundTickers } from "@/lib/fund-report";
import { count } from "@/lib/plural";
import { DEFAULT_TREND, TREND_PERIODS, type TrendDays } from "@/lib/price-trend";
import { whenFree } from "@/lib/when-free";

import { BoxPositions } from "./box-positions";
import { HoldingRows } from "./holding-rows";
import { PriceChanges } from "./price-changes";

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
 */
export function ClassBoxes({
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
}: {
  /** Já filtradas (moeda, classe e busca). */
  positions: Position[];
  holdings: Holding[];
  classes: ClassSlice[];
  currency: CurrencyCode;
  assetClass: AssetClass | null;
  search: string;
  netWorth: string | null;
  showMarket: boolean;
  hidden: boolean;
  email: string;
}) {
  const [order, setOrder] = useState(() => loadClassOrder(email, currency));
  const [days, setDays] = useState<TrendDays>(DEFAULT_TREND);
  const [dragging, setDragging] = useState<AssetClass | null>(null);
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
  });

  function place(source: AssetClass, target: AssetClass) {
    const next = moveClass(sortedClasses(currency, order), source, target);
    setOrder(next);
    saveClassOrder(email, currency, next);
    setMoved(`${CLASS_LABEL[source]} mudou de lugar.`);
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-muted text-sm">
          Arraste uma caixa pelo título, ou use as setas, para mudar a ordem.
          <span className="hidden md:inline">
            {" "}
            Clique no nome de uma coluna para ordenar por ela.
          </span>
        </p>
        {showMarket && (
          <div
            role="group"
            aria-label="Período do gráfico de preço"
            className="bg-mist inline-flex rounded-full p-1 text-sm font-medium"
          >
            {TREND_PERIODS.map((period) => (
              <button
                key={period.days}
                type="button"
                aria-pressed={days === period.days}
                onClick={() => setDays(period.days)}
                className={`focus-visible:outline-brand rounded-full px-3 py-1.5 focus-visible:outline-2 ${
                  days === period.days
                    ? "bg-surface text-ink shadow-sm"
                    : "text-muted hover:text-ink"
                }`}
              >
                {period.label}
              </button>
            ))}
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
      {boxes.map((box, index) => (
        <section
          key={box.assetClass}
          aria-labelledby={`caixa-${box.assetClass}`}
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
            onDrag={setDragging}
            previous={boxes[index - 1]?.assetClass ?? null}
            next={boxes[index + 1]?.assetClass ?? null}
            onPlace={place}
          />
          {box.rows.length > 0 && (
            <BoxPositions
              box={box}
              days={drawn}
              showMarket={showMarket}
              hidden={hidden}
              onPrice={setShowing}
              bookValues={books}
            />
          )}
          {box.holdings.length > 0 && (
            <HoldingRows holdings={box.holdings} netWorth={netWorth} hidden={hidden} />
          )}
        </section>
      ))}
      <p className="text-muted text-xs">
        &quot;Comprar?&quot; usa só as suas metas, o preço teto e o limite por ativo. Não é
        recomendação de compra.
      </p>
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

function BoxHeader({
  box,
  currency,
  hidden,
  onDrag,
  previous,
  next,
  onPlace,
}: {
  box: ClassBox;
  currency: CurrencyCode;
  hidden: boolean;
  onDrag: (assetClass: AssetClass | null) => void;
  previous: AssetClass | null;
  next: AssetClass | null;
  onPlace: (source: AssetClass, target: AssetClass) => void;
}) {
  const name = CLASS_LABEL[box.assetClass];
  return (
    <header
      draggable
      onDragStart={(event) => {
        event.dataTransfer.effectAllowed = "move";
        event.dataTransfer.setData("text/plain", name);
        onDrag(box.assetClass);
      }}
      onDragEnd={() => onDrag(null)}
      className="flex cursor-grab flex-wrap items-center justify-between gap-x-6 gap-y-2 p-4 active:cursor-grabbing"
    >
      <div className="flex min-w-0 items-center gap-3">
        <span
          aria-hidden="true"
          className="h-8 w-1.5 shrink-0 rounded-full"
          style={{ background: CLASS_COLOR[box.assetClass] }}
        />
        <div>
          <h3 id={`caixa-${box.assetClass}`} className="font-display text-lg font-semibold">
            {name}
          </h3>
          <p className="text-muted text-sm">
            {count(box.rows.length + box.holdings.length, "ativo")}
            {box.weight !== null && ` · ${formatShare(box.weight, hidden)} da carteira`}
          </p>
        </div>
      </div>
      <div className="flex w-full items-center justify-between gap-4 sm:w-auto">
        <div className="sm:text-right">
          <p className="text-lg font-semibold tabular-nums">
            {formatMoney(box.value, currency, hidden)}
          </p>
          <p className="text-muted text-xs tabular-nums">
            aplicado {formatMoney(box.cost, currency, hidden)}
          </p>
        </div>
        <div className="flex gap-1">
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
        </div>
      </div>
    </header>
  );
}
