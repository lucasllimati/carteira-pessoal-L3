"use client";

import Link from "next/link";
import { useMemo, useState } from "react";

import { DonutChart, sliceColor } from "@/components/charts/donut-chart";
import { LoadError } from "@/components/load-error";
import { useAssetProfiles } from "@/components/use-asset-profiles";
import type { AssetClass, ClassSlice, Holding, Position, TickerTarget } from "@/lib/api";
import { CLASS_LABEL } from "@/lib/classes";
import {
  DIMENSIONS,
  distribution,
  distributionBasis,
  type Dimension,
  type ProfileInfo,
} from "@/lib/distribution";
import type { CurrencyCode } from "@/lib/format";
import { formatMoney } from "@/lib/format";
import { EmptyState } from "@/components/card";
import { targetView } from "@/lib/target-compare";

import { DistributionCompare } from "./distribution-compare";

const CHIP =
  "border-line hover:border-muted focus-visible:outline-brand aria-pressed:bg-accent aria-pressed:text-on-accent aria-pressed:border-accent rounded-full border px-3 py-1.5 focus-visible:outline-2";
const OTHER_KEY = "__outros__";

/**
 * Distribuição da carteira (plano 2026-11-28-asset-distribution): rosca e lista do valor
 * atual da moeda escolhida (a mercado; sem cotação, pelo custo), por tipo, ativo, setor, segmento, gestora, administrador
 * ou região, filtrável por classe (ex.: só FIIs por ativo). A lista traz todas as
 * partes; a rosca junta a cauda em "Outros". O cadastro (setor, segmento, gestora) fica
 * em Posições → Cadastro dos ativos. Ao abrir, a gestora e o administrador dos FIIs vêm sozinhos dos dados
 * abertos da CVM (nada sai do computador); a B3 só no clique.
 */
export function DistributionCard({
  positions,
  holdings,
  classSlices,
  tickerTargets,
  currency,
  hidden,
}: {
  positions: Position[];
  holdings: Holding[];
  /** Totais e metas por classe (`Portfolio.classes`), para comparar o tipo com a meta. */
  classSlices: ClassSlice[];
  /** Metas por ativo dentro da classe (`Portfolio.ticker_targets`). */
  tickerTargets: TickerTarget[];
  currency: CurrencyCode;
  hidden: boolean;
}) {
  const profiles = useAssetProfiles();
  const [dimension, setDimension] = useState<Dimension>("classe");
  const [assetClass, setAssetClass] = useState<AssetClass | null>(null);
  const [compare, setCompare] = useState(false);
  const [hovered, setHovered] = useState<string | null>(null);
  const [pinned, setPinned] = useState<string | null>(null);
  const active = hovered ?? pinned;

  const byTicker = useMemo(() => {
    const map: Record<string, ProfileInfo> = {};
    if (profiles.state.kind === "ready") {
      // A região automática da API usa a moeda da posição aberta; aqui só a escolhida vale
      // e o resto sai de `defaultRegion` com a moeda de cada posição (ativo em duas moedas).
      for (const item of profiles.state.data) {
        map[item.ticker] = {
          sector: item.sector,
          segment: item.segment,
          manager: item.manager,
          administrator: item.administrator,
          region: item.region_auto ? undefined : item.region,
        };
      }
    }
    return map;
  }, [profiles.state]);
  const classes = useMemo(() => {
    const present = new Set<AssetClass>();
    for (const p of positions) if (p.currency === currency) present.add(p.asset_class);
    for (const h of holdings) {
      if (h.currency === currency && !h.is_emergency_reserve && !h.closed)
        present.add(h.asset_class);
    }
    return [...present];
  }, [positions, holdings, currency]);
  const chosenClass = assetClass && classes.includes(assetClass) ? assetClass : null;
  const result = useMemo(
    () =>
      distribution({
        currency,
        dimension,
        positions,
        holdings,
        profiles: byTicker,
        assetClass: chosenClass,
      }),
    [currency, dimension, positions, holdings, byTicker, chosenClass],
  );
  const target = useMemo(
    () =>
      targetView({
        dimension,
        chosenClass,
        classes,
        currency,
        positions,
        holdings,
        classSlices,
        tickerTargets,
        parts: result.parts,
      }),
    [
      dimension,
      chosenClass,
      classes,
      currency,
      positions,
      holdings,
      classSlices,
      tickerTargets,
      result.parts,
    ],
  );
  const comparing = compare && target.ready;
  const needsProfiles = dimension !== "classe" && dimension !== "ativo";
  const waiting = needsProfiles && profiles.state.kind === "loading";
  const dimensionLabel = DIMENSIONS.find((d) => d.id === dimension)?.label ?? "";
  const shownCount = result.parts.filter((part) => !part.folded).length;
  const reset = () => {
    setHovered(null);
    setPinned(null);
  };

  return (
    <section
      aria-labelledby="distribuicao"
      className="bg-surface @container min-w-0 rounded-2xl p-5 sm:p-6"
    >
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <h2 id="distribuicao" className="font-display text-lg font-semibold">
          Distribuição da carteira
        </h2>
        <Link
          href="/cadastro"
          className="text-brand focus-visible:outline-brand rounded-sm text-sm font-semibold whitespace-nowrap hover:underline focus-visible:outline-2"
        >
          Editar cadastro
        </Link>
      </div>
      <p className="text-muted mt-1 text-sm">
        {distributionBasis(result)} Renda fixa e outros entram pelo saldo informado, e a reserva
        fica de fora.
      </p>
      <div className="mt-4 flex flex-col gap-2">
        <div
          role="group"
          aria-label="Agrupar por"
          className="flex flex-wrap gap-2 text-sm font-medium"
        >
          {DIMENSIONS.map((option) => (
            <button
              key={option.id}
              type="button"
              aria-pressed={dimension === option.id}
              onClick={() => {
                setDimension(option.id);
                reset();
              }}
              className={CHIP}
            >
              {option.label}
            </button>
          ))}
        </div>
        {classes.length > 1 && (
          <div
            role="group"
            aria-label="Classe"
            className="flex flex-wrap items-center gap-2 text-sm"
          >
            <span className="text-muted mr-1">Classe</span>
            {[null, ...classes].map((option) => (
              <button
                key={option ?? "todas"}
                type="button"
                aria-pressed={chosenClass === option}
                onClick={() => {
                  setAssetClass(option);
                  reset();
                }}
                className={CHIP}
              >
                {option ? CLASS_LABEL[option] : "Todas"}
              </button>
            ))}
          </div>
        )}
        {target.ready && (
          <div role="group" aria-label="Meta" className="flex flex-wrap items-center gap-2 text-sm">
            <button
              type="button"
              aria-pressed={compare}
              onClick={() => {
                setCompare(!compare);
                reset();
              }}
              className={CHIP}
            >
              Comparar com a meta
            </button>
          </div>
        )}
        {!target.ready && target.hint && <p className="text-muted text-sm">{target.hint}</p>}
      </div>

      {profiles.state.kind === "error" && needsProfiles && (
        <LoadError message={profiles.state.message} onRetry={profiles.reload} className="mt-4" />
      )}
      {waiting ? (
        <div
          role="status"
          aria-busy="true"
          className="mt-5 grid items-center gap-6 @xl:grid-cols-[16rem_minmax(0,1fr)]"
        >
          <span className="bg-mist mx-auto block aspect-square w-full max-w-[16rem] animate-pulse rounded-full" />
          <span className="sr-only">Carregando o cadastro dos ativos…</span>
        </div>
      ) : comparing && target.ready && result.parts.length > 0 ? (
        <DistributionCompare
          comparison={target.comparison}
          currency={currency}
          hidden={hidden}
          subject={dimension === "ativo" ? "ativo" : "tipo"}
          valueLabel={result.quoted > 0 ? "Valor atual" : "Total"}
          notes={target.notes}
        />
      ) : result.parts.length === 0 ? (
        <div className="mt-6">
          <EmptyState action={{ label: "Lançar uma compra", href: "/lancamentos" }}>
            Nada investido nesta moeda ainda.
          </EmptyState>
        </div>
      ) : (
        <div className="mt-5 grid items-start gap-6 @xl:grid-cols-[16rem_minmax(0,1fr)]">
          <div className="@xl:sticky @xl:top-4">
            <DonutChart
              slices={result.slices.map((slice, index) => ({
                key: slice.key,
                label: slice.label,
                percent: slice.percent,
                text: formatMoney(slice.amount, currency, hidden),
                color: sliceColor(index, Boolean(slice.other)),
              }))}
              totalLabel={result.quoted > 0 ? "Valor atual" : "Total"}
              totalText={formatMoney(result.total, currency, hidden)}
              active={active}
              onActive={setHovered}
              ariaLabel={`Distribuição por ${dimensionLabel.toLowerCase()}: ${result.parts
                .map((s) => `${s.label} ${s.percent.toLocaleString("pt-BR")}%`)
                .join(", ")}`}
            />
          </div>
          <ol className="relative flex max-h-[28rem] flex-col gap-1 overflow-y-auto pr-1">
            {result.parts.map((part, index) => {
              const sliceKey = part.folded ? OTHER_KEY : part.key;
              const highlighted = active === part.key || (part.folded && active === OTHER_KEY);
              return (
                <li key={part.key}>
                  <button
                    type="button"
                    aria-pressed={pinned === sliceKey}
                    onClick={() => setPinned(pinned === sliceKey ? null : sliceKey)}
                    onMouseEnter={() => setHovered(sliceKey)}
                    onMouseLeave={() => setHovered(null)}
                    onFocus={() => setHovered(sliceKey)}
                    onBlur={() => setHovered(null)}
                    className={`focus-visible:outline-brand grid w-full grid-cols-[0.75rem_minmax(0,1fr)_auto_3.5rem] items-center gap-3 rounded-lg px-2 py-1.5 text-left text-sm focus-visible:outline-2 ${highlighted ? "bg-mist" : ""}`}
                  >
                    <span
                      aria-hidden="true"
                      className="size-3 rounded-sm"
                      style={{ background: sliceColor(index, part.folded) }}
                    />
                    <span className="min-w-0 truncate font-medium">
                      {part.label}
                      {part.folded && <span className="sr-only"> (junto em Outros na rosca)</span>}
                    </span>
                    <span className="tabular-nums">
                      {formatMoney(part.amount, currency, hidden)}
                    </span>
                    <span className="text-muted text-right tabular-nums">
                      {part.percent.toLocaleString("pt-BR", { minimumFractionDigits: 1 })}%
                    </span>
                  </button>
                </li>
              );
            })}
          </ol>
        </div>
      )}
      {!comparing && result.parts.length > shownCount && (
        <p className="text-muted mt-2 text-xs">
          Na rosca, a partir da {shownCount + 1}ª parte tudo fica em &quot;Outros&quot; (cinza); a
          lista mostra cada uma.
        </p>
      )}
      {needsProfiles && !waiting && result.parts.some((part) => part.label.startsWith("Sem ")) && (
        <p className="text-muted mt-4 text-sm">
          Tem ativo sem {dimensionLabel.toLowerCase()} no cadastro.{" "}
          <Link
            href="/cadastro"
            className="text-brand focus-visible:outline-brand rounded-sm font-semibold hover:underline focus-visible:outline-2"
          >
            Completar o cadastro
          </Link>
        </p>
      )}
      {currency !== "BRL" && (
        <p className="text-muted mt-4 text-xs">
          Real e dólar ficam separados (a conversão pela PTAX ainda não existe aqui).
        </p>
      )}
    </section>
  );
}
